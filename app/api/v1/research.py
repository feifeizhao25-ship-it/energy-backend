"""Research API — paper search, trend data, technology insights."""
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Query

from app.core.dependencies import get_current_user_id

router = APIRouter(prefix="/research")


# ── Mock paper database ────────────────────────────────────────────────────────
_MOCK_PAPERS = [
    {
        "id": "arxiv:2403.12345",
        "title": "Advances in Bifacial Solar Module Technology and Performance Modeling",
        "authors": "Chen, W., Rodriguez, M., Al-Rashid, K., et al.",
        "year": 2024,
        "citations": 87,
        "abstract": "This paper presents a comprehensive review of bifacial solar PV module technology, covering albedo effects, energy yield modeling, and bankability considerations for utility-scale deployments.",
        "doi": "10.1016/j.solmat.2024.112345",
        "url": "https://doi.org/10.1016/j.solmat.2024.112345",
        "journal": "Solar Energy Materials and Solar Cells",
        "keywords": ["bifacial", "solar", "PV", "energy yield", "albedo"],
    },
    {
        "id": "arxiv:2402.67890",
        "title": "Levelized Cost of Energy Trajectories for Offshore Wind: A Global Analysis",
        "authors": "Kowalski, J., Svensson, A., Park, S.",
        "year": 2024,
        "citations": 143,
        "abstract": "We analyze LCOE trends for offshore wind across 15 markets from 2015-2030, incorporating turbine technology improvements, supply chain dynamics, and regional cost factors.",
        "doi": "10.1016/j.renene.2024.098765",
        "url": "https://doi.org/10.1016/j.renene.2024.098765",
        "journal": "Renewable Energy",
        "keywords": ["offshore wind", "LCOE", "global", "cost", "turbine"],
    },
    {
        "id": "arxiv:2401.11111",
        "title": "Battery Energy Storage System Degradation: Mechanisms and Economic Impact",
        "authors": "Li, X., Thompson, R., Müller, H.",
        "year": 2024,
        "citations": 62,
        "abstract": "This study quantifies economic losses from BESS capacity degradation across different chemistries (LFP, NMC, LTO), providing operational guidance for optimal cycling strategies.",
        "doi": "10.1016/j.est.2024.110234",
        "url": "https://doi.org/10.1016/j.est.2024.110234",
        "journal": "Journal of Energy Storage",
        "keywords": ["BESS", "battery", "degradation", "LFP", "NMC", "storage"],
    },
    {
        "id": "nrel:tp-2024-888",
        "title": "Solar Resource Classification and Bankability Assessment: International Best Practices",
        "authors": "NREL Technical Report",
        "year": 2024,
        "citations": 218,
        "abstract": "Defines a four-class international solar resource classification system (Class I–IV) based on GHI thresholds, and provides bankability assessment frameworks for lenders and investors.",
        "doi": "10.2172/2024888",
        "url": "https://www.nrel.gov/docs/fy24osti/888.pdf",
        "journal": "NREL Technical Report",
        "keywords": ["solar resource", "classification", "GHI", "bankability", "Class I", "Class II"],
    },
    {
        "id": "arxiv:2312.55555",
        "title": "Agrivoltaic Systems: Dual Land Use for Food and Energy Production",
        "authors": "Dinesh, H., Pearce, J.M., Sánchez, C.",
        "year": 2023,
        "citations": 195,
        "abstract": "Comprehensive meta-analysis of agrivoltaic installations worldwide, showing 20-30% crop yield improvements under bifacial panels and 8-15% PV output gains from microclimate cooling effects.",
        "doi": "10.1016/j.rser.2023.113456",
        "url": "https://doi.org/10.1016/j.rser.2023.113456",
        "journal": "Renewable and Sustainable Energy Reviews",
        "keywords": ["agrivoltaic", "dual land use", "food", "solar", "agriculture"],
    },
    {
        "id": "iea:rep-2024-nze",
        "title": "World Energy Outlook 2024 — Net Zero by 2050 Pathways",
        "authors": "International Energy Agency",
        "year": 2024,
        "citations": 1842,
        "abstract": "The IEA's flagship annual report analyzing global energy transition pathways, investment requirements, and technology roadmaps needed to achieve net-zero emissions by 2050.",
        "doi": None,
        "url": "https://www.iea.org/reports/world-energy-outlook-2024",
        "journal": "IEA Report",
        "keywords": ["net zero", "energy transition", "IEA", "investment", "2050"],
    },
]

# ── Mock trend data ────────────────────────────────────────────────────────────
_TREND_DATA = {
    "lcoe_solar": {
        "unit": "USD/MWh",
        "series": [
            {"year": 2015, "value": 115.0, "yoy_change": -15.2},
            {"year": 2016, "value": 95.0,  "yoy_change": -17.4},
            {"year": 2017, "value": 79.0,  "yoy_change": -16.8},
            {"year": 2018, "value": 66.0,  "yoy_change": -16.5},
            {"year": 2019, "value": 55.0,  "yoy_change": -16.7},
            {"year": 2020, "value": 45.0,  "yoy_change": -18.2},
            {"year": 2021, "value": 38.0,  "yoy_change": -15.6},
            {"year": 2022, "value": 41.0,  "yoy_change": 7.9},
            {"year": 2023, "value": 36.0,  "yoy_change": -12.2},
            {"year": 2024, "value": 32.0,  "yoy_change": -11.1},
        ],
    },
    "lcoe_wind": {
        "unit": "USD/MWh",
        "series": [
            {"year": 2015, "value": 64.0,  "yoy_change": -8.5},
            {"year": 2016, "value": 59.0,  "yoy_change": -7.8},
            {"year": 2017, "value": 54.0,  "yoy_change": -8.5},
            {"year": 2018, "value": 50.0,  "yoy_change": -7.4},
            {"year": 2019, "value": 46.0,  "yoy_change": -8.0},
            {"year": 2020, "value": 42.0,  "yoy_change": -8.7},
            {"year": 2021, "value": 38.0,  "yoy_change": -9.5},
            {"year": 2022, "value": 40.0,  "yoy_change": 5.3},
            {"year": 2023, "value": 37.0,  "yoy_change": -7.5},
            {"year": 2024, "value": 34.0,  "yoy_change": -8.1},
        ],
    },
    "capacity_gw": {
        "unit": "GW (cumulative installed)",
        "series": [
            {"year": 2015, "value": 227.0,  "yoy_change": 28.5},
            {"year": 2016, "value": 295.0,  "yoy_change": 29.9},
            {"year": 2017, "value": 395.0,  "yoy_change": 33.9},
            {"year": 2018, "value": 505.0,  "yoy_change": 27.8},
            {"year": 2019, "value": 627.0,  "yoy_change": 24.2},
            {"year": 2020, "value": 773.0,  "yoy_change": 23.3},
            {"year": 2021, "value": 942.0,  "yoy_change": 21.9},
            {"year": 2022, "value": 1185.0, "yoy_change": 25.8},
            {"year": 2023, "value": 1608.0, "yoy_change": 35.7},
            {"year": 2024, "value": 2150.0, "yoy_change": 33.7},
        ],
    },
    "investment_usd": {
        "unit": "USD billion (annual new investment)",
        "series": [
            {"year": 2015, "value": 286.0, "yoy_change": 4.4},
            {"year": 2016, "value": 297.0, "yoy_change": 3.8},
            {"year": 2017, "value": 324.0, "yoy_change": 9.1},
            {"year": 2018, "value": 332.0, "yoy_change": 2.5},
            {"year": 2019, "value": 363.0, "yoy_change": 9.3},
            {"year": 2020, "value": 389.0, "yoy_change": 7.2},
            {"year": 2021, "value": 472.0, "yoy_change": 21.3},
            {"year": 2022, "value": 558.0, "yoy_change": 18.2},
            {"year": 2023, "value": 623.0, "yoy_change": 11.6},
            {"year": 2024, "value": 712.0, "yoy_change": 14.3},
        ],
    },
}


# ── GET /research/papers ───────────────────────────────────────────────────────
@router.get("/papers")
async def search_papers(
    q: str = Query(..., min_length=2, description="Search query"),
    year_from: Optional[int] = Query(None, ge=2000, le=2030),
    year_to: Optional[int] = Query(None, ge=2000, le=2030),
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=50),
    user_id: str = Depends(get_current_user_id),
):
    """Search academic papers on renewable energy topics."""
    q_lower = q.lower()
    results = [
        p for p in _MOCK_PAPERS
        if q_lower in p["title"].lower()
        or q_lower in p["abstract"].lower()
        or any(q_lower in kw.lower() for kw in p["keywords"])
    ]

    if year_from:
        results = [p for p in results if p["year"] >= year_from]
    if year_to:
        results = [p for p in results if p["year"] <= year_to]

    results.sort(key=lambda x: x["citations"], reverse=True)

    total = len(results)
    start = (page - 1) * page_size
    items = results[start: start + page_size]

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": max(1, (total + page_size - 1) // page_size),
    }


# ── GET /research/trends ───────────────────────────────────────────────────────
@router.get("/trends")
async def get_trends(
    metric: str = Query(
        "lcoe_solar",
        pattern="^(lcoe_solar|lcoe_wind|capacity_gw|investment_usd)$",
    ),
    period: str = Query("5y", pattern="^(1y|3y|5y|10y)$"),
    user_id: str = Depends(get_current_user_id),
):
    """Return historical trend data for key renewable energy metrics."""
    data = _TREND_DATA.get(metric, _TREND_DATA["lcoe_solar"])

    year_cutoff = {
        "1y": 2024, "3y": 2022, "5y": 2020, "10y": 2015,
    }[period]

    filtered = [s for s in data["series"] if s["year"] >= year_cutoff]

    return {
        "metric": metric,
        "unit": data["unit"],
        "period": period,
        "series": filtered,
        "source": "IRENA, IEA, BloombergNEF, BNEF (compiled)",
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }


# ── GET /research/market-trends ────────────────────────────────────────────────
@router.get("/market-trends")
async def market_trends(
    region: str = Query("global"),
    user_id: str = Depends(get_current_user_id),
):
    """Return high-level market trend summary."""
    return {
        "region": region,
        "solar_capex_trend": "declining",
        "solar_capex_2024_usd_per_mw": 850000,
        "wind_capex_trend": "stable",
        "wind_capex_2024_usd_per_mw": 1350000,
        "battery_prices_usd_per_kwh": 98,
        "battery_price_trend": "declining 12% YoY",
        "policy_support": "strong — IRA (US), REPowerEU, GBI (India)",
        "global_capacity_gw_2024": 2150,
        "annual_investment_bn_usd_2024": 712,
        "source": "IEA World Energy Outlook 2024, BNEF",
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }


# ── GET /research/technologies/{tech} ─────────────────────────────────────────
@router.get("/technologies/{tech_type}")
async def technology_info(
    tech_type: str,
    user_id: str = Depends(get_current_user_id),
):
    """Return technology snapshot for a given renewable technology."""
    tech_db = {
        "solar": {
            "technology": "Utility-Scale Solar PV",
            "description": "Photovoltaic systems converting sunlight to electricity using silicon cells.",
            "maturity": "commercial",
            "typical_efficiency": 0.225,
            "cost_per_kw_2024": 850,
            "lcoe_usd_per_mwh_2024": 32,
            "lifespan_years": 30,
            "capacity_factor_range": "0.15–0.35 depending on location",
            "global_installed_gw": 1850,
        },
        "wind": {
            "technology": "Onshore Wind",
            "description": "Wind turbines converting kinetic energy to electricity via rotating blades.",
            "maturity": "commercial",
            "typical_efficiency": None,
            "cost_per_kw_2024": 1350,
            "lcoe_usd_per_mwh_2024": 34,
            "lifespan_years": 25,
            "capacity_factor_range": "0.25–0.50 depending on site",
            "global_installed_gw": 1170,
        },
        "storage": {
            "technology": "Battery Energy Storage (BESS)",
            "description": "Lithium-ion battery systems for grid-scale energy storage and flexibility.",
            "maturity": "commercial",
            "typical_efficiency": 0.90,
            "cost_per_kwh_2024": 98,
            "lcoe_usd_per_mwh_2024": 85,
            "lifespan_years": 15,
            "capacity_factor_range": "Cycle-dependent",
            "global_installed_gwh": 185,
        },
    }
    info = tech_db.get(tech_type.lower())
    if not info:
        return {"technology": tech_type, "description": "Technology data not available"}
    return info
