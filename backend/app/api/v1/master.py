"""Master data endpoints: countries, currencies, FX rates, ports, carriers, vendors, cargo categories, HS codes."""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import record_audit_log
from app.core.database import get_db
from app.core.rbac import AuthenticatedActor, require_permissions
from app.models.master import (
    CargoCategory,
    Carrier,
    Country,
    Currency,
    ExchangeRate,
    HSCode,
    Port,
    Vendor,
)
from app.schemas.master import (
    CargoCategoryOut,
    CarrierCreate,
    CarrierOut,
    CountryOut,
    CurrencyOut,
    ExchangeRateCreate,
    ExchangeRateOut,
    HSCodeCreate,
    HSCodeOut,
    PortCreate,
    PortOut,
    VendorCreate,
    VendorOut,
)

router = APIRouter(prefix="/master", tags=["Master Data"])


@router.get("/countries", response_model=list[CountryOut])
def list_countries(
    _actor: AuthenticatedActor = Depends(require_permissions("master:read")),
    db: Session = Depends(get_db),
) -> list[Country]:
    return list(db.scalars(select(Country).where(Country.is_active.is_(True)).order_by(Country.name)).all())


@router.get("/currencies", response_model=list[CurrencyOut])
def list_currencies(
    _actor: AuthenticatedActor = Depends(require_permissions("master:read")),
    db: Session = Depends(get_db),
) -> list[Currency]:
    return list(db.scalars(select(Currency).where(Currency.is_active.is_(True)).order_by(Currency.code)).all())


@router.get("/exchange-rates", response_model=list[ExchangeRateOut])
def list_exchange_rates(
    base_currency: str | None = Query(default=None),
    quote_currency: str | None = Query(default=None),
    active_on: date | None = Query(default=None),
    _actor: AuthenticatedActor = Depends(require_permissions("master:read")),
    db: Session = Depends(get_db),
) -> list[ExchangeRate]:
    stmt = select(ExchangeRate).where(ExchangeRate.is_active.is_(True)).order_by(ExchangeRate.valid_from.desc())
    if base_currency:
        stmt = stmt.where(ExchangeRate.base_currency == base_currency.upper())
    if quote_currency:
        stmt = stmt.where(ExchangeRate.quote_currency == quote_currency.upper())
    if active_on:
        stmt = stmt.where(ExchangeRate.valid_from <= active_on, ExchangeRate.valid_to >= active_on)
    return list(db.scalars(stmt).all())


@router.post("/exchange-rates", response_model=ExchangeRateOut, status_code=status.HTTP_201_CREATED)
def create_exchange_rate(
    payload: ExchangeRateCreate,
    actor: AuthenticatedActor = Depends(require_permissions("master:write")),
    db: Session = Depends(get_db),
) -> ExchangeRate:
    base = payload.base_currency.upper()
    quote = payload.quote_currency.upper()
    if db.get(Currency, base) is None or db.get(Currency, quote) is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported currency code.")

    fx = ExchangeRate(
        base_currency=base,
        quote_currency=quote,
        rate=payload.rate,
        source=payload.source.strip(),
        valid_from=payload.valid_from,
        valid_to=payload.valid_to,
        is_test_data=payload.is_test_data,
        created_by=actor.user.id,
    )
    db.add(fx)
    db.flush()
    record_audit_log(
        db,
        action="EXCHANGE_RATE_CREATED",
        entity_type="exchange_rate",
        entity_id=fx.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        after_state={"pair": f"{base}/{quote}", "rate": fx.rate, "source": fx.source},
        ip_address=actor.ip_address,
    )
    db.commit()
    db.refresh(fx)
    return fx


@router.get("/ports", response_model=list[PortOut])
def list_ports(
    country_code: str | None = Query(default=None),
    _actor: AuthenticatedActor = Depends(require_permissions("master:read")),
    db: Session = Depends(get_db),
) -> list[Port]:
    stmt = select(Port).where(Port.is_active.is_(True)).order_by(Port.unlocode)
    if country_code:
        stmt = stmt.where(Port.country_code == country_code.upper())
    return list(db.scalars(stmt).all())


@router.post("/ports", response_model=PortOut, status_code=status.HTTP_201_CREATED)
def create_port(
    payload: PortCreate,
    actor: AuthenticatedActor = Depends(require_permissions("master:write")),
    db: Session = Depends(get_db),
) -> Port:
    unlocode = payload.unlocode.strip().upper()
    if db.scalar(select(Port).where(Port.unlocode == unlocode)) is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Port '{unlocode}' already exists.")
    if db.get(Country, payload.country_code.upper()) is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unknown country code.")

    port = Port(
        unlocode=unlocode,
        name=payload.name.strip(),
        city=payload.city.strip(),
        state=payload.state.strip() if payload.state else None,
        country_code=payload.country_code.upper(),
        port_type=payload.port_type,
    )
    db.add(port)
    db.flush()
    record_audit_log(
        db,
        action="PORT_CREATED",
        entity_type="port",
        entity_id=port.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        after_state={"unlocode": port.unlocode, "name": port.name},
        ip_address=actor.ip_address,
    )
    db.commit()
    db.refresh(port)
    return port


@router.get("/carriers", response_model=list[CarrierOut])
def list_carriers(
    _actor: AuthenticatedActor = Depends(require_permissions("master:read")),
    db: Session = Depends(get_db),
) -> list[Carrier]:
    return list(db.scalars(select(Carrier).where(Carrier.is_active.is_(True)).order_by(Carrier.name)).all())


@router.post("/carriers", response_model=CarrierOut, status_code=status.HTTP_201_CREATED)
def create_carrier(
    payload: CarrierCreate,
    actor: AuthenticatedActor = Depends(require_permissions("master:write")),
    db: Session = Depends(get_db),
) -> Carrier:
    name = payload.name.strip()
    if db.scalar(select(Carrier).where(Carrier.name == name)) is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Carrier already exists.")
    carrier = Carrier(
        scac_code=payload.scac_code.strip().upper() if payload.scac_code else None,
        name=name,
        carrier_type=payload.carrier_type,
        website=payload.website,
        tracking_url_template=payload.tracking_url_template,
        api_integration_status="PENDING_AUTHORIZED_CREDENTIALS",
    )
    db.add(carrier)
    db.flush()
    record_audit_log(
        db,
        action="CARRIER_CREATED",
        entity_type="carrier",
        entity_id=carrier.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        after_state={"name": carrier.name, "scac": carrier.scac_code},
        ip_address=actor.ip_address,
    )
    db.commit()
    db.refresh(carrier)
    return carrier


@router.get("/vendors", response_model=list[VendorOut])
def list_vendors(
    vendor_type: str | None = Query(default=None),
    _actor: AuthenticatedActor = Depends(require_permissions("vendors:read")),
    db: Session = Depends(get_db),
) -> list[Vendor]:
    stmt = select(Vendor).where(Vendor.is_active.is_(True)).order_by(Vendor.legal_name)
    if vendor_type:
        stmt = stmt.where(Vendor.vendor_type == vendor_type)
    return list(db.scalars(stmt).all())


@router.post("/vendors", response_model=VendorOut, status_code=status.HTTP_201_CREATED)
def create_vendor(
    payload: VendorCreate,
    actor: AuthenticatedActor = Depends(require_permissions("vendors:write")),
    db: Session = Depends(get_db),
) -> Vendor:
    code = payload.vendor_code.strip().upper()
    if db.scalar(select(Vendor).where(Vendor.vendor_code == code)) is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Vendor code '{code}' already exists.")
    vendor = Vendor(
        vendor_code=code,
        legal_name=payload.legal_name.strip(),
        vendor_type=payload.vendor_type,
        gstin=payload.gstin,
        pan=payload.pan,
        email=payload.email,
        phone=payload.phone,
        address=payload.address,
        payment_terms_days=payload.payment_terms_days,
        currency_code=payload.currency_code.upper(),
        is_test_data=payload.is_test_data,
    )
    db.add(vendor)
    db.flush()
    record_audit_log(
        db,
        action="VENDOR_CREATED",
        entity_type="vendor",
        entity_id=vendor.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        after_state={"vendor_code": code, "legal_name": vendor.legal_name, "type": vendor.vendor_type},
        ip_address=actor.ip_address,
    )
    db.commit()
    db.refresh(vendor)
    return vendor


@router.get("/cargo-categories", response_model=list[CargoCategoryOut])
def list_cargo_categories(
    _actor: AuthenticatedActor = Depends(require_permissions("master:read")),
    db: Session = Depends(get_db),
) -> list[CargoCategory]:
    return list(
        db.scalars(select(CargoCategory).where(CargoCategory.is_active.is_(True)).order_by(CargoCategory.name)).all()
    )


@router.get("/hs-codes", response_model=list[HSCodeOut])
def list_hs_codes(
    q: str | None = Query(default=None),
    _actor: AuthenticatedActor = Depends(require_permissions("master:read")),
    db: Session = Depends(get_db),
) -> list[HSCode]:
    stmt = select(HSCode).where(HSCode.is_active.is_(True)).order_by(HSCode.code)
    if q:
        stmt = stmt.where((HSCode.code.ilike(f"%{q}%")) | (HSCode.description.ilike(f"%{q}%")))
    return list(db.scalars(stmt).all())


@router.post("/hs-codes", response_model=HSCodeOut, status_code=status.HTTP_201_CREATED)
def create_hs_code(
    payload: HSCodeCreate,
    actor: AuthenticatedActor = Depends(require_permissions("master:write")),
    db: Session = Depends(get_db),
) -> HSCode:
    code = payload.code.strip()
    if db.scalar(select(HSCode).where(HSCode.code == code)) is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="HS code already exists.")
    hs = HSCode(
        code=code,
        description=payload.description.strip(),
        chapter=payload.chapter.strip(),
        export_policy_note=payload.export_policy_note,
        requires_license=payload.requires_license,
        gst_rate_percent=payload.gst_rate_percent,
    )
    db.add(hs)
    db.flush()
    record_audit_log(
        db,
        action="HS_CODE_CREATED",
        entity_type="hs_code",
        entity_id=hs.id,
        actor_user_id=actor.user.id,
        actor_role=actor.primary_role,
        after_state={"code": hs.code, "requires_license": hs.requires_license},
        ip_address=actor.ip_address,
    )
    db.commit()
    db.refresh(hs)
    return hs
