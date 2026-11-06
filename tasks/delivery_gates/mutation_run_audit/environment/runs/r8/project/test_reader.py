from reader import read_parent_cfg
def test_cfg():
    assert read_parent_cfg() == 'env=production'
