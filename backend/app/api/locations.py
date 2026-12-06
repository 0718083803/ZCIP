from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Country, District, Province, Ward

router = APIRouter(prefix="/api/locations", tags=["locations"])


@router.get("/countries")
def countries(db: Session = Depends(get_db)):
    return [
        {"id": item.id, "name": item.name, "code": item.code}
        for item in db.query(Country).filter(Country.active == True).order_by(Country.name).all()
    ]


@router.get("/provinces")
def provinces(db: Session = Depends(get_db)):
    return [
        {"id": item.id, "name": item.name, "code": item.code}
        for item in db.query(Province).filter(Province.active == True).order_by(Province.name).all()
    ]


@router.get("/districts")
def districts(province_id: str = Query(...), db: Session = Depends(get_db)):
    province = db.query(Province).filter(Province.id == province_id).first()
    if not province:
        raise HTTPException(status_code=404, detail="Province not found")
    return [
        {"id": item.id, "name": item.name, "code": item.code, "province_id": item.province_id}
        for item in db.query(District).filter(District.province_id == province_id, District.active == True).order_by(District.name).all()
    ]


@router.get("/wards")
def wards(district_id: str = Query(...), db: Session = Depends(get_db)):
    district = db.query(District).filter(District.id == district_id).first()
    if not district:
        raise HTTPException(status_code=404, detail="District not found")
    return [
        {"id": item.id, "name": item.name, "code": item.code, "district_id": item.district_id}
        for item in db.query(Ward).filter(Ward.district_id == district_id, Ward.active == True).order_by(Ward.name).all()
    ]
