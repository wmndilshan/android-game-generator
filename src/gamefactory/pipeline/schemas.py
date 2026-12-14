"""Pydantic schemas for LLM-structured pipeline outputs."""
from typing import List, Literal

from pydantic import BaseModel, Field

class EntitySpec(BaseModel):
    id: str = Field(description="snake_case identifier")
    type: Literal["enemy", "boss", "collectible", "prop", "npc", "obstacle"]
    asset_query: str = Field(default="", description="2-3 words to search a CC0 model library")


class GameSpec(BaseModel):
    title: str
    kit: Literal["shooter", "racing", "runner", "platformer", "blank", "story"] = Field(
        description="shooter: FPS, third-person, top-down shooters, survival, wave defense, brawlers. racing: kart/car racing. runner: endless lane runner. platformer: side-view jumping. story: Episode-style interactive romance/drama with dialogue and choices. blank: puzzle, simulation, adventure or anything else."
    )
    genre: List[str]
    dimension: Literal["2D", "3D"]
    camera: Literal["first_person", "third_person", "top_down", "side", "fixed"]
    environment: str = Field(description="setting such as forest, desert, city, space")
    orientation: Literal["landscape", "portrait"] = "landscape"
    entities: List[EntitySpec]
    mechanics: List[str]
    ui: List[str]
    weapons: List[str] = []
    win_condition: str
    lose_condition: str
    ground_texture_query: str = Field(default="", description="2-3 words to search a PBR ground texture")
    sky_query: str = Field(default="", description="2-3 words to search an HDRI sky")


class FeatureItem(BaseModel):
    id: str = Field(description="short kebab-case id")
    title: str
    detail: str = Field(description="acceptance check: player action, on-screen result, extend-kit or scripts/systems/Name.gd, and what kit baseline must stay")


class FeaturePlan(BaseModel):
    features: List[FeatureItem] = Field(min_length=3, max_length=8)


class Reference(BaseModel):
    title: str
    url: str = ""
    takeaway: str


class DesignBrief(BaseModel):
    art_direction: str
    look_preset: Literal["daylight", "sunset", "overcast", "night", "neon"] = Field(default="daylight", description="lighting mood that best fits the researched art direction")
    palette: List[str] = Field(description="4-6 hex colours")
    feel_targets: List[str]
    mechanics_notes: List[str]
    asset_ideas: List[str]
    references: List[Reference] = []


class ClarifyQuestion(BaseModel):
    dimension: Literal["loop", "goal", "challenge", "controls", "world", "look", "feel"]
    question: str
    options: List[str]


class ClarifyQuestions(BaseModel):
    questions: List[ClarifyQuestion] = Field(max_length=3)


