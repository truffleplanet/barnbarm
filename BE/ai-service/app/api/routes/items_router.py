from fastapi import APIRouter
from app.models.item import Item, ItemCreateIn, ItemCreateOut


items_router = APIRouter(prefix='/items', tags=['Items'])


@items_router.get('/')
def get_items() -> list[Item]:
    return Item(name='item 1', price=10, stock=20, available=True)

@items_router.post('/')
def add_item(item: ItemCreateIn) -> ItemCreateOut:
    return ItemCreateOut(id=1)
