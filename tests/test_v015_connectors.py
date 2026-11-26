from pathlib import Path
from warehouse_des.physical.operational_lanes import AisleConnector,bin_column_from_bin,aisle_depth_fraction
def test_connector_one_at_a_time():
 c=AisleConnector("C","W07"); assert c.request("P1"); assert not c.request("P2"); assert c.release("P1")=="P2"
def test_bin_depth():
 assert bin_column_from_bin("W074505")==45
 assert aisle_depth_fraction("W079905") > aisle_depth_fraction("W071005")
def test_ui():
 x=Path("studio/static/lane_showcase.html").read_text(); assert 'id="connectors"' in x; assert "Waiting at connector" in x; assert "Bin Column" in x; assert 'corridor(705,30,32,555,"V")' not in x
