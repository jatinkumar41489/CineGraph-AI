from dotenv import load_dotenv


load_dotenv()


limit = 1000


csv_path = "data/wiki_movie_plots_deduped.csv"


# For Cache Configuration

CACHE_TTL = 600


CACHE_SIZE = 128


MAX_HISTORY_TURNS = 8


# For Bounded Prompt Size and Full Result Pagination
MAX_HISTORY_CHARS = 5000


MAX_EVIDENCE_CHARS = 5500


PAGE_SIZE = 50


MAX_RATE_LIMIT_WAIT = 25


MAX_PLAN_CALLS = 5


# For Movie Entity Resolution

MOVIE_TITLES_CACHE_TTL = 600


MAX_CONTEXT_EVIDENCE_CHARS = 10000
