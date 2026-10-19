"""The JSON:API document shape of the UK Trade Tariff (XI) service, read as typed models."""

from pydantic import BaseModel, JsonValue


class Ref(BaseModel):
    type: str
    id: str


class Relation(BaseModel):
    data: Ref | list[Ref] | None = None

    @property
    def refs(self) -> list[Ref]:
        return self.data if isinstance(self.data, list) else [self.data] if self.data else []


class Item(BaseModel):
    type: str
    id: str
    attributes: dict[str, JsonValue] = {}
    relationships: dict[str, Relation] = {}

    def refs(self, name: str) -> list[Ref]:
        relation = self.relationships.get(name)
        return relation.refs if relation is not None else []

    def text(self, name: str) -> str | None:
        value = self.attributes.get(name)
        return value if isinstance(value, str) and value else None


class Document(BaseModel):
    data: Item | None = None
    included: list[Item] = []

    def index(self) -> dict[tuple[str, str], Item]:
        return {(item.type, item.id): item for item in self.included}
