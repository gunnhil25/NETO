from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import Annotation
from app.schemas import AnnotationCreate, AnnotationOut, AnnotationUpdate

router = APIRouter(prefix="/api/annotations", tags=["annotations"])


@router.get("", response_model=list[AnnotationOut])
async def list_annotations(db: AsyncSession = Depends(get_db)) -> list[Annotation]:
    res = await db.execute(select(Annotation).order_by(Annotation.id))
    return list(res.scalars().all())


@router.post("", response_model=AnnotationOut, status_code=status.HTTP_201_CREATED)
async def create_annotation(
    payload: AnnotationCreate, db: AsyncSession = Depends(get_db)
) -> Annotation:
    ann = Annotation(**payload.model_dump())
    db.add(ann)
    await db.commit()
    await db.refresh(ann)
    return ann


@router.patch("/{annotation_id}", response_model=AnnotationOut)
async def update_annotation(
    annotation_id: int, payload: AnnotationUpdate, db: AsyncSession = Depends(get_db)
) -> Annotation:
    ann = await db.get(Annotation, annotation_id)
    if not ann:
        raise HTTPException(status_code=404, detail="Annotation not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(ann, field, value)
    await db.commit()
    await db.refresh(ann)
    return ann


@router.delete("/{annotation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_annotation(
    annotation_id: int, db: AsyncSession = Depends(get_db)
) -> None:
    ann = await db.get(Annotation, annotation_id)
    if not ann:
        raise HTTPException(status_code=404, detail="Annotation not found")
    await db.delete(ann)
    await db.commit()
