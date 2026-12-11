from utils.self_healing import SelfHealingLocator

relax = lambda xp: SelfHealingLocator._generate_relaxed_xpaths(None, xp)


def test_slash_inside_predicate_is_not_treated_as_a_tag():
    """//header//a[contains(@href,'/datasets')] used to relax to the invalid //datasets')]"""
    assert all("datasets')]" != x[2:] for x in relax("//header//a[contains(@href,'/datasets')]"))


def test_last_segment_still_relaxes_to_its_tag():
    assert "//img" in relax("//footer//img[@alt='OSDMA Logo']")
