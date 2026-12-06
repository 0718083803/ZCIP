from pathlib import Path

from openpyxl import load_workbook

from ..database import SessionLocal, init_db
from ..models import Country, District, Province, Ward

SOURCE = "UN OCHA COD-AB Zimbabwe, zwe_admin_boundaries.xlsx, released 2026-01-26"
WORKBOOK = Path(__file__).resolve().parents[3] / "zwe_admin_boundaries.xlsx"


def import_geography() -> dict:
    if not WORKBOOK.exists():
        raise FileNotFoundError(f"COD-AB workbook not found: {WORKBOOK}")

    init_db()
    workbook = load_workbook(WORKBOOK, read_only=True, data_only=True)
    db = SessionLocal()

    try:
        country = db.query(Country).filter(Country.code == "ZW").first()
        if not country:
            country = Country(name="Zimbabwe", code="ZW", active=True, source=SOURCE)
            db.add(country)
            db.flush()

        provinces = {}
        for row in workbook["zwe_admin1"].iter_rows(min_row=2, values_only=True):
            name = row[0]
            code = row[4]
            if not name:
                continue
            province = db.query(Province).filter(Province.code == code).first()
            if not province:
                province = Province(country_id=country.id, name=name, code=code, active=True, source=SOURCE)
                db.add(province)
                db.flush()
            provinces[code] = province

        districts = {}
        for row in workbook["zwe_admin2"].iter_rows(min_row=2, values_only=True):
            name = row[0]
            code = row[4]
            province_code = row[9]
            if not name or not province_code:
                continue
            district = db.query(District).filter(District.code == code).first()
            province = provinces.get(province_code)
            if province and not district:
                district = District(province_id=province.id, name=name, code=code, active=True, source=SOURCE)
                db.add(district)
                db.flush()
            districts[code] = district

        wards = 0
        for row in workbook["zwe_admin3"].iter_rows(min_row=2, values_only=True):
            name = row[0]
            code = row[4]
            district_code = row[9]
            if not name or not district_code:
                continue
            district = districts.get(district_code)
            if district and not db.query(Ward).filter(Ward.code == code).first():
                db.add(Ward(district_id=district.id, name=name, code=code, active=True, source=SOURCE))
                wards += 1

        db.commit()
        return {
            "country": 1,
            "provinces": db.query(Province).count(),
            "districts": db.query(District).count(),
            "wards_imported_or_available": db.query(Ward).count(),
            "wards_added_this_run": wards,
            "source": SOURCE,
        }
    finally:
        db.close()
        workbook.close()


if __name__ == "__main__":
    print(import_geography())
