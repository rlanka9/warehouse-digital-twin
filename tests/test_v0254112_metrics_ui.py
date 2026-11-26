from pathlib import Path

def test_order_line_task_metrics_are_distinct():
    html=(Path(__file__).resolve().parents[1]/"studio/static/network_simulation.html").read_text(encoding="utf-8")
    assert 'Orders Released' in html
    assert 'Pick Lines Released' in html
    assert 'Tasks Created' in html
    assert "ORDER_PICK_COMPLETE" in html
    assert "operationalMetrics" in html
    assert "Capacity Check" in html
    assert "$('mOrders').textContent=m.ordersCompleted" in html
