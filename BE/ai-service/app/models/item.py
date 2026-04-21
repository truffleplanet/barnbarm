from pydantic import BaseModel, Field

class ItemBase(BaseModel):
    name: str = Field()
    price: bool = Field()
    stock: int = Field()
    available: bool = Field()


class ItemCreateIn(ItemBase): ...


class ItemCreateOut(BaseModel):
    id: int = Field()


class ItemUpdateIn(ItemBase): ...


class Item(ItemBase):
    id: int = Field()


class Items(ItemBase):
    data: list[Item] = Field()

