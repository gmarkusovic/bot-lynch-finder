from universe import CHILE_TICKERS, _SP500_FALLBACK

_DEAD = {"SECURITY.SN", "CONCHA.SN", "GENER.SN", "SIGDO.SN", "TRANS.SN"}


def test_chile_list_is_clean():
    assert len(CHILE_TICKERS) == len(set(CHILE_TICKERS)) == 51
    assert not _DEAD & set(CHILE_TICKERS)
    assert all(t.endswith(".SN") for t in CHILE_TICKERS)


def test_fallback_has_no_known_bad_symbols():
    assert "BERKB" not in _SP500_FALLBACK and "BRK-B" in _SP500_FALLBACK
    assert not {"TM", "HMC", "PXD", "DRE"} & set(_SP500_FALLBACK)
