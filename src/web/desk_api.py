"""HTTP routes for the Prime Minister's desk, and for connecting an AI model.

Anything that waits for a model runs outside the session lock, on a copy of the
facts, and its answer is dropped if the game has moved on in the meantime.
"""

from __future__ import annotations

from collections import OrderedDict
from typing import Any, Callable, Dict, List, Optional
import uuid

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from src.i18n import tr
from src.dmaster import narrator
from src.dmaster.llm_client import CLIENT, AIError
from src.dmaster.settings import PROVIDERS, load_settings, merge_settings, save_settings
from src.game.dilemmas import DILEMMAS
from src.game.foresight import scenes
from src.game.instruments import describe_reach
from src.game.translator import Draft, translate


class DraftRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1200)


class EnvisionRequest(BaseModel):
    draft_id: str
    route: str = ""


class OptionRequest(BaseModel):
    key: str
    option: int = Field(ge=0, le=5)


class DecideRequest(BaseModel):
    draft_id: str
    route: str
    answers_dilemma: bool = False


class ProgrammeRequest(BaseModel):
    pledges: List[str] = Field(max_length=6)


class AISettingsRequest(BaseModel):
    provider: str = Field(max_length=20)
    model: str = Field("", max_length=120)
    base_url: str = Field("", max_length=300)
    api_key: Optional[str] = Field(None, max_length=400)
    test_only: bool = False


class DraftBook:
    """The last few drafts, kept on the server so the browser cannot alter one."""

    def __init__(self, size: int = 12) -> None:
        self.size = size
        self.entries: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()

    def add(self, desk, draft: Draft) -> str:
        key = uuid.uuid4().hex[:12]
        self.entries[key] = {"desk": desk, "month": desk.month, "draft": draft, "forecasts": {}}
        while len(self.entries) > self.size:
            self.entries.popitem(last=False)
        return key

    def get(self, key: str, desk) -> Dict[str, Any]:
        entry = self.entries.get(key)
        if entry is None or entry["desk"] is not desk or entry["month"] != desk.month:
            raise HTTPException(409, tr("This draft is out of date. Write it again."))
        return entry


def build_router(session: Callable[[], Any], lock) -> APIRouter:
    router = APIRouter(prefix="/api")
    book = DraftBook()

    def desk():
        return session().campaign.desk

    def refuse(exc: Exception) -> HTTPException:
        return HTTPException(409, str(exc))

    @router.post("/desk/draft")
    def draft_decision(req: DraftRequest) -> Dict[str, Any]:
        with lock:
            here = desk()
            macro, politics = here.macro.clone(), here.politics
        try:
            draft = translate(req.text, macro, politics)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        with lock:
            if here is not desk() or here.month != macro.month_tick:
                raise HTTPException(409, tr("The month changed while the office was drafting. Try again."))
            draft = here.fit(draft)
            return {"draft_id": book.add(here, draft), "draft": here.draft_payload(draft), "ai": CLIENT.status()}

    @router.post("/desk/envision")
    def envision(req: EnvisionRequest) -> Dict[str, Any]:
        with lock:
            here = desk()
            entry = book.get(req.draft_id, here)
            draft = entry["draft"]
            try:
                forecast = entry["forecasts"].get(req.route) or here.envision(draft, req.route)
            except ValueError as exc:
                raise refuse(exc) from exc
            entry["forecasts"][req.route] = forecast
            names = {k: a.name for k, a in here.politics.stakeholders.items()}
        return {"forecast": forecast, "scenes": scenes(draft.title, forecast, draft.risks, draft.voices, names), "live": False}

    @router.post("/desk/imagine")
    def imagine(req: EnvisionRequest) -> Dict[str, Any]:
        """Ask the connected model to picture the forecast. The figures stay the simulation's."""
        with lock:
            here = desk()
            entry = book.get(req.draft_id, here)
            forecast = entry["forecasts"].get(req.route)
            if forecast is None:
                raise HTTPException(409, tr("Look ahead first."))
            draft, macro, politics = entry["draft"], here.macro.clone(), here.politics
        if not CLIENT.is_live:
            raise HTTPException(409, tr("Connect an AI model to get written scenes."))
        written = narrator.imagine(draft, forecast, macro, politics)
        if not written:
            raise HTTPException(502, CLIENT.last_error or tr("The model did not answer."))
        return {"scenes": written, "live": True}

    @router.post("/desk/decide")
    def decide(req: DecideRequest) -> Dict[str, Any]:
        with lock:
            here = desk()
            entry = book.get(req.draft_id, here)
            try:
                record = here.decide(entry["draft"], req.route, entry["forecasts"].get(req.route), req.answers_dilemma)
            except ValueError as exc:
                raise refuse(exc) from exc
            book.entries.pop(req.draft_id, None)
            session().sync_current()
            return {"decision": here.record_payload(record), "state": session().get_full_payload()}

    @router.post("/desk/dilemma/envision")
    def envision_option(req: OptionRequest) -> Dict[str, Any]:
        with lock:
            here = desk()
            if here.active is None or here.active.key != req.key or req.option >= len(DILEMMAS[req.key].options):
                raise HTTPException(409, tr("That situation has already been settled."))
            draft = here.option_draft(DILEMMAS[req.key].options[req.option])
            try:
                forecast = here.envision(draft)
            except ValueError as exc:
                raise refuse(exc) from exc
            names = {k: a.name for k, a in here.politics.stakeholders.items()}
        return {"forecast": forecast, "scenes": scenes(draft.title, forecast, draft.risks, draft.voices, names), "live": False}

    @router.post("/desk/dilemma")
    def answer(req: OptionRequest) -> Dict[str, Any]:
        with lock:
            try:
                outcome = desk().answer(req.key, req.option)
            except ValueError as exc:
                raise refuse(exc) from exc
            session().sync_current()
            return {"outcome": outcome, "state": session().get_full_payload()}

    @router.post("/desk/programme")
    def programme(req: ProgrammeRequest) -> Dict[str, Any]:
        with lock:
            try:
                desk().choose_programme(req.pledges)
            except ValueError as exc:
                raise refuse(exc) from exc
            return session().get_full_payload()

    @router.get("/desk/reach")
    def reach() -> Dict[str, Any]:
        return {"instruments": describe_reach()}

    @router.post("/desk/narrate")
    def narrate() -> Dict[str, Any]:
        """One live call after a month has ended: the press, a letter, and a word from the chief of staff."""
        with lock:
            here = desk()
            if here.narration is not None:
                return {"narration": here.narration, "live": True}
            month, macro, politics = here.month, here.macro.clone(), here.politics
            report, timeline = here.report, [t for t in here.timeline if t["month"] >= here.month - 2]
        if not CLIENT.is_live or report is None:
            return {"narration": None, "live": False}
        written = narrator.narrate(report, timeline, macro, politics)
        with lock:
            if written is None or here is not desk() or here.month != month:
                return {"narration": None, "live": False}
            here.narration = written
            for story in written["press"]:
                session().politics._news(story["outlet"], story["headline"], story["body"], "NEUTRAL")
            session().sync_current()
            return {"narration": written, "live": True}

    @router.get("/ai")
    def ai_status() -> Dict[str, Any]:
        return {
            "status": CLIENT.status(),
            "providers": [
                {"id": p.provider_id, "label": p.label, "default_model": p.default_model, "needs_key": p.needs_key,
                 "key_url": p.key_url, "default_base_url": p.default_base_url if p.custom_url else "",
                 "custom_url": p.custom_url}
                for p in PROVIDERS.values()
            ],
        }

    @router.post("/ai")
    def ai_save(req: AISettingsRequest) -> Dict[str, Any]:
        try:
            chosen = merge_settings(CLIENT.settings, req.provider, req.model, req.base_url, req.api_key)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        seconds = None
        if chosen.configured:
            try:
                seconds = round(CLIENT.test_connection(chosen), 1)
            except AIError as exc:
                raise HTTPException(422, str(exc)) from exc
        if not req.test_only:
            try:
                save_settings(chosen)
            except OSError as exc:
                raise HTTPException(500, tr("The settings could not be saved on this computer.")) from exc
            CLIENT.configure(load_settings())
        return {"status": CLIENT.status(), "seconds": seconds}

    return router
