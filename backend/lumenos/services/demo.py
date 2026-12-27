"""A worked example. It contains written context only; any images come from you running it."""

from sqlalchemy.orm import Session

from ..models import MemoryProposal, Project
from . import accounts, context
from .accounts import Actor

ITEMS = [
    ("brief", "Campaign brief", "Launch campaign for Aria One, a small electric city car. Show it as calm architecture, not as speed. "
     "Images run on station billboards and in a printed booklet.", False),
    ("brand", "Halden Motors", "Quiet, precise, slightly austere. The car is always the only machine in the frame. "
     "Never show logos, number plates or lettering.", True),
    ("palette", "Campaign colours", "Bone white bodywork, warm grey concrete, one amber accent light. Avoid blue neon.", False),
    ("style", "Photographic language", "Photographic, medium format, long lens. Soft directional light with deep, clean shadows. Matte surfaces.", False),
    ("character", "Mira", "Mira is an architect in her fifties with cropped silver hair and a long charcoal wool coat. "
     "She looks at the building, never at the camera. She works in [[The Foundry]].", False),
    ("world", "The Foundry", "A converted casting hall: board-marked concrete, a sawtooth glass roof, polished floor with drains. "
     "Light falls from the north side.", False),
    ("world", "Harbour terrace", "An empty granite terrace above a harbour at low tide, with rusted bollards and a long horizon.", False),
    ("constraint", "House rules", "No people other than Mira. No motion blur. No rain or wet streets.", False),
    ("technical", "Delivery", "Leave clean space in the upper third for a headline. Keep the car fully inside the frame.", False),
    ("note", "Abandoned route", "An earlier idea used a desert highway at sunset. The client rejected it as generic.", False),
]


def create_demo(db: Session, actor: Actor) -> Project:
    project = accounts.create_project(
        db, actor, "Aria One launch", "Example project: a launch campaign for a fictional electric car.", budget_usd=5.0, is_demo=True
    )
    for kind, title, body, pinned in ITEMS:
        context.add_item(db, actor, project.id, kind, title, body, pinned=pinned)
    db.add(MemoryProposal(project_id=project.id, kind="preference", text="Prefer: the car seen in profile, low in the frame."))
    db.flush()
    return project
