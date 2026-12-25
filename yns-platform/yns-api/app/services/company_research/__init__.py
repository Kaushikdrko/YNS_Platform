from .models import ResearchLimits, ResearchResult

__all__ = ["ResearchLimits", "ResearchResult", "research_company"]


def __getattr__(name: str):
    if name == "research_company":
        # The API also imports the response models with research disabled.
        from .service import research_company

        return research_company
    raise AttributeError(name)
