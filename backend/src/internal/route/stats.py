from typing import Literal

from fastapi import APIRouter, Depends, Query

from src.core.dependency import get_analytics_service, get_current_admin
from src.model.user import User
from src.service.analytics import PageViewService
from src.utils.log import get_logger
from src.utils.response import success

logger = get_logger(__name__)

stats_route = APIRouter(prefix="/stats", tags=["stats"])

StatsRange = Literal["all", "30d", "7d", "1d"]
RANGE_DAYS: dict[str, int | None] = {"all": None, "30d": 30, "7d": 7, "1d": 1}


@stats_route.get("")
async def get_stats(
    range: StatsRange = Query("30d"),
    _admin: User = Depends(get_current_admin),
    analytics_service: PageViewService = Depends(get_analytics_service),
):
    """Return aggregated stats for the admin dashboard — admin-only.

    Includes page views, unique visitors, top paths, top referrers,
    and job breakdown by origin and status. ``range`` is one of
    all, 30d, 7d, 1d.
    """
    stats = await analytics_service.get_stats(days=RANGE_DAYS[range])
    return success(data=stats)
