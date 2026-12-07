
import pytest

from app.ai_engineering.legal_rag.query_normalization import (
    normalize_legal_query,
)


@pytest.mark.parametrize(
    "query, expected",
    [
        (
            "Quelles sont les conditions de licenciement du salarié en Tunisie ?",
            "conditions de licenciement du salarié en Tunisie",
        ),
        (
            "Quels sont les droits du locataire en Tunisie ?",
            "droits du locataire en Tunisie",
        ),
        (
            "Comment constituer une société à responsabilité limitée ?",
            "constituer une société à responsabilité limitée",
        ),
        (
            "Loi n° 57-1 du 29 juillet 1957",
            "Loi n° 57-1 du 29 juillet 1957",
        ),
        (
            "Protection des données à caractère personnel",
            "Protection des données à caractère personnel",
        ),
        (
            "Organisation provisoire des pouvoirs publics",
            "Organisation provisoire des pouvoirs publics",
        ),
        (
            "Licenciement sans préavis",
            "Licenciement sans préavis",
        ),
        (
            "Le salarié ne peut pas être licencié",
            "Le salarié ne peut pas être licencié",
        ),
        (
            "  Code   du   travail  ",
            "Code du travail",
        ),
        (
            "Comment ?",
            "Comment ?",
        ),
    ],
)
def test_normalize_legal_query(query, expected):

    assert normalize_legal_query(query) == expected


@pytest.mark.parametrize("query", ["", "   ", "\n"])
def test_empty_query(query):

    with pytest.raises(ValueError):
        normalize_legal_query(query)
