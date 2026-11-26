from pathlib import Path
def test_trend():
 x=Path("studio/static/lane_showcase.html").read_text()
 assert "function renderTrend()" in x
 assert "Math.ceil(rawMax/25)*25" in x
 assert "sim-lastTrendSample>=30" in x
 assert 'id="trendMax"' in x and 'id="trendDots"' in x
 assert "145-Math.min(120,v*2)" not in x
