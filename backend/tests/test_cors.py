from app.core.config import Settings


def test_cors_origins_ignore_trailing_slash_and_blanks():
    settings = Settings(cors_origins="https://smiley-phi.vercel.app/, http://localhost:5173,,")
    assert settings.cors_origin_list == ["https://smiley-phi.vercel.app", "http://localhost:5173"]
