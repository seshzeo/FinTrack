
from fastapi import APIRouter, Depends, HTTPException
from pymongo.asynchronous.database import AsyncDatabase

from app.core.auth import get_current_user
from app.db.mongo import get_database
from app.modules.categories.schemas import (
    CategoryCreate,
    CategoryResponse,
    CategoryUpdate,
)
from app.modules.categories.service import (
    add_category,
    list_categories,
    rename_category,
    remove_category,
)


router = APIRouter(
    prefix="/categories",
    tags=["Categories"],
)


@router.get("", response_model=list[CategoryResponse])
async def get_categories(
    database: AsyncDatabase = Depends(get_database),
    user: dict = Depends(get_current_user),
) -> list[CategoryResponse]:
    """Возвращает список всех категорий."""

    categories = await list_categories(database, user["_id"])

    return [
        CategoryResponse(
            id=str(category["_id"]),
            name=category["name"],
            is_default=category["is_default"],
            created_at=category["created_at"],
            updated_at=category["updated_at"],
        )
        for category in categories
    ]


@router.post("", response_model=CategoryResponse, status_code=201)
async def create_category(
    payload: CategoryCreate,
    database: AsyncDatabase = Depends(get_database),
    user: dict = Depends(get_current_user),
) -> CategoryResponse:
    try:
        category = await add_category(database, user["_id"], payload.name)
    except ValueError as error:
        if "уже существует" in str(error):
            raise HTTPException(
                status_code=409,
                detail="Категория с таким названием уже существует",
            ) from error
        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error
    
    return CategoryResponse(
        id=str(category["_id"]),
        name=category["name"],
        is_default=category["is_default"],
        created_at=category["created_at"],
        updated_at=category["updated_at"],
    )


@router.put("/{category_id}", response_model=CategoryResponse)
async def update_category(
    category_id: str,
    payload: CategoryUpdate,
    database: AsyncDatabase = Depends(get_database),
    user: dict = Depends(get_current_user),
) -> CategoryResponse:
    try:
        category = await rename_category(
            database,
            user["_id"],
            category_id,
            payload.name,
        )
    except PermissionError as error:
        raise HTTPException(403, str(error)) from error
    except LookupError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error),
        ) from error
    except ValueError as error:
        if "уже существует" in str(error):
            raise HTTPException(
                status_code=409,
                detail=str(error),
            ) from error
        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error

    return CategoryResponse(
        id=str(category["_id"]),
        name=category["name"],
        is_default=category["is_default"],
        created_at=category["created_at"],
        updated_at=category["updated_at"],
    )


@router.delete("/{category_id}", status_code=204)
async def delete_category(
    category_id: str,
    database: AsyncDatabase = Depends(get_database),
    user: dict = Depends(get_current_user),
) -> None:
    try:
        await remove_category(database, user["_id"], category_id)
    except PermissionError as error:
        raise HTTPException(403, str(error)) from error
    except LookupError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error),
        ) from error
    except ValueError as error:
        raise HTTPException(
            status_code=409,
            detail=str(error),
        ) from error
