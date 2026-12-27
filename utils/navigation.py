"""Five Week 1 workspace screens and one data-source utility."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Screen:
    path: str
    title: str
    icon: str
    default: bool = False


NAVIGATION = (
    Screen("pages/dashboard.py", "Overview", ":material/dashboard:", True),
    Screen("pages/complaint_analytics.py", "Complaint Analytics", ":material/monitoring:"),
    Screen("pages/customer_explorer.py", "Customer Explorer", ":material/manage_search:"),
    Screen("pages/product_opportunities.py", "Product Opportunities", ":material/lightbulb:"),
    Screen("pages/prd_studio.py", "PRD Studio", ":material/description:"),
    Screen("pages/data_sources.py", "Data Sources", ":material/database:"),
)
SCREENS = {screen.title: screen for screen in NAVIGATION}
