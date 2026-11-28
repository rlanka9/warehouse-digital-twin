/* Parking shares the Designer's active layout, canvas, history and project store. */
const parkingModes = ['forklift', 'picker', 'amr', 'agv'];
let parkingPreview = [], parkingPreviewLayout = null;
let parkingReport = null, parkingReportKey = '', parkingReportGraph = null, parkingValidationRequest = 0;
let parkingAutoValidation;

function newParkingBay(x, y, fields = {}) {
  return {id: uid('park'), type: 'parking_position',
    name: 'Parking ' + ((model.parking_positions?.length || 0) + 1),
    x_ft: x, y_ft: y, length_ft: 8, width_ft: 4, orientation_deg: 0,
    clearance_ft: 0, zone_id: null, resource_types: ['forklift'],
    dedicated_resource_id: '', enabled: true, access: {}, ...fields};
}

function parkingChanges() {
  parkingValidationRequest++;
  parkingReport = null;
  $('parkingFeedback').textContent = 'Validate parking to refresh bay and access checks.';
  delete model.travel_graph?.parking;
  markDirty();
}

function parkingInput(parent, label, value, change, options = {}) {
  const row = document.createElement('label');
  row.textContent = label;
  const input = document.createElement(options.choices ? 'select' : 'input');
  if (options.choices) {
    for (const [id, name] of options.choices) input.add(new Option(name, id));
  } else input.type = options.type || 'text';
  if (input.type === 'checkbox') input.checked = Boolean(value);
  else input.value = value ?? '';
  if (input.type === 'number') input.step = 'any';
  input.onchange = () => {
    const result = input.type === 'number' ? (input.value === '' ? null : input.valueAsNumber) :
      input.type === 'checkbox' ? input.checked : input.value;
    snapshot(false);
    change(result);
    parkingChanges();
    render();
    showProps();
  };
  row.append(input);
  parent.append(row);
}

function parkingZoneChoices() {
  return [['', 'None'], ...(model.parking_zones || []).map(z => [z.id, z.name])];
}

function showParkingEditor() {
  const panel = $('parkingEditor');
  const bay = selected?.type === 'parking_position';
  const zone = selected?.type === 'parking_zone';
  panel.classList.toggle('hidden', !(bay || zone) || Boolean(subselected));
  if (panel.classList.contains('hidden')) return false;
  $('none').classList.add('hidden');
  $('props').classList.add('hidden');
  $('trafficPointProps').style.display = 'none';
  panel.replaceChildren();
  const item = selected;
  const title = document.createElement('strong');
  title.textContent = bay ? 'Parking position' : 'Parking zone';
  panel.append(title);
  const field = (label, key, options) => parkingInput(panel, label, item[key],
    value => {item[key] = value;}, options);
  field('Name', 'name');
  const sizes = bay ? [['Length', 'length_ft'], ['Width', 'width_ft'], ['Clearance', 'clearance_ft']] :
    [['Width', 'width_ft'], ['Height', 'height_ft']];
  for (const [label, key] of [['X', 'x_ft'], ['Y', 'y_ft'], ...sizes]) {
    field(label + ' (ft)', key, {type: 'number'});
  }
  field('Enabled', 'enabled', {type: 'checkbox'});
  for (const mode of parkingModes) {
    parkingInput(panel, mode, item.resource_types?.includes(mode), enabled => {
      item.resource_types = (item.resource_types || []).filter(value => value !== mode);
      if (enabled) item.resource_types.push(mode);
    }, {type: 'checkbox'});
  }
  if (bay) {
    field('Orientation (degrees)', 'orientation_deg', {type: 'number'});
    field('Parking zone', 'zone_id', {choices: parkingZoneChoices()});
    field('Dedicated resource ID', 'dedicated_resource_id');
    const access = item.access || {};
    parkingInput(panel, 'Travel node ID', access.node_id, value => {
      item.access = {...item.access, node_id: value.trim()};
    });
    for (const [axis, key] of [['X', 'x_ft'], ['Y', 'y_ft']]) {
      parkingInput(panel, 'Access ' + axis + ' (ft)', access[key],
        value => {item.access = {...item.access, [key]: value};}, {type: 'number'});
    }
    parkingButton(panel, 'Pick access on canvas', () => setTool('parkingAccess'));
  } else {
    parkingButton(panel, item.access ? 'Change path connection' : 'Connect to path', pickParkingZoneAccess);
    if (item.access) parkingButton(panel, 'Disconnect from path', () => {
      snapshot(false);
      delete item.access;
      parkingChanges();
      select(item);
      void validateDesignerParking();
    });
  }
  const result = parkingReport?.[bay ? 'positions' : 'zones'].find(row => row.id === item.id);
  if (result) {
    const status = document.createElement('div');
    status.className = 'status';
    status.textContent = [...result.errors, ...(result.connection_errors || [])].join('. ') ||
      (bay ? 'Parking node ' + result.node_id + ' via access ' + result.access_node_id + ' (' + result.mapping_distance_ft + ' ft)' :
        result.access_node_id ? `Path access ${result.access_node_id} · ${result.executable_capacity || 0} executable bays` :
          'Compiled capacity ' + result.capacity);
    panel.append(status);
  }
  parkingButton(panel, bay ? 'Delete parking position' : 'Delete parking zone', deleteParkingSelection);
  return true;
}

function parkingButton(parent, label, action) {
  const button = document.createElement('button');
  button.type = 'button';
  button.textContent = label;
  button.onclick = action;
  parent.append(button);
}

function deleteParkingSelection() {
  snapshot(false);
  const id = selected.id;
  if (selected.type === 'parking_zone') {
    model.parking_zones = model.parking_zones.filter(item => item.id !== id);
    for (const bay of model.parking_positions || []) if (bay.zone_id === id) bay.zone_id = null;
  } else model.parking_positions = model.parking_positions.filter(item => item.id !== id);
  selected = null;
  parkingChanges();
  render();
  showProps();
}

function drawParkingObject(layer, item, preview = false) {
  const bay = item.type === 'parking_position';
  const x = px(item.x_ft), y = px(item.y_ft);
  const width = px(bay ? item.length_ft : item.width_ft);
  const height = px(bay ? item.width_ft : item.height_ft);
  if (![x, y, width, height].every(Number.isFinite) || width <= 0 || height <= 0) return;
  const group = el('g', {'data-parking-id': item.id, 'data-parking-preview': preview,
    opacity: item.enabled === false ? .4 : 1}, layer);
  const access = item.access || {};
  const mapped = access.node_id ? graph().nodes.find(node => node.id === access.node_id) : null;
  const ax = access.x_ft ?? mapped?.x_ft, ay = access.y_ft ?? mapped?.y_ft;
  if (bay && Number.isFinite(ax) && Number.isFinite(ay)) {
    el('line', {x1: x, y1: y, x2: px(ax), y2: px(ay), stroke: '#86f4ba',
      'stroke-dasharray': '3 3', 'pointer-events': 'none'}, group);
  }
  if (!bay && !preview) {
    const resolved = parkingReport?.zones.find(zone => zone.id === item.id)?.access_point;
    const entrance = resolved || item.access;
    if (Number.isFinite(entrance?.x_ft) && Number.isFinite(entrance?.y_ft)) {
      const ex = px(entrance.x_ft), ey = px(entrance.y_ft);
      const nearX = Math.max(x, Math.min(x+width, ex)), nearY = Math.max(y, Math.min(y+height, ey));
      el('line', {x1:ex, y1:ey, x2:nearX, y2:nearY, stroke:'#63e6a4', 'stroke-width':2,
        'stroke-dasharray':'4 3', 'pointer-events':'none', 'data-parking-entrance':item.id}, group);
      el('circle', {cx:ex, cy:ey, r:4, fill:'#63e6a4', stroke:'#0a2532', 'pointer-events':'none'}, group);
    }
  }
  const rect = el('rect', {x: bay ? x - width/2 : x, y: bay ? y - height/2 : y,
    width, height, rx: 2, fill: bay ? '#176047' : 'none',
    stroke: selected?.id === item.id ? '#fff297' : '#63e6a4',
    'stroke-width': selected?.id === item.id ? 2 : 1.5,
    'stroke-dasharray': preview || !bay ? '5 3' : 'none',
    'pointer-events': preview ? 'none' : bay ? 'all' : 'stroke',
    transform: bay ? 'rotate(' + (+item.orientation_deg || 0) + ' ' + x + ' ' + y + ')' : ''}, group);
  if (!preview) rect.onclick = event => {
    if (tool !== 'select') return;
    event.stopPropagation();
    select(item);
  };
  const label = el('text', {x: bay ? x : x + 4, y: bay ? y + 3 : y + 12,
    'text-anchor': bay ? 'middle' : 'start', 'pointer-events': 'none',
    fill: '#a9f3cf', 'font-size': 9}, group);
  label.textContent = bay ? 'P' : item.name;
  el('title', {}, group).textContent = item.name;
}

function currentParkingKey() {
  return JSON.stringify([activeWarehouse().id, model.parking_zones, model.parking_positions,
    activeWarehouse().supply]);
}

function renderParking() {
  const layer = $('parkingLayer');
  $('parkingIdleStrategy').value = activeWarehouse().supply.parking_idle_strategy || 'STAY_AT_LAST_ELIGIBLE_LOCATION';
  const zones = model.parking_zones || [], positions = model.parking_positions || [];
  $('connectParkingZone').disabled = selected?.type !== 'parking_zone';
  layer.replaceChildren();
  if (parkingPreviewLayout !== model) {
    parkingPreview = [];
    parkingPreviewLayout = model;
    parkingReport = null;
    $('parkingFeedback').textContent = 'Validate parking to check bay and access configuration.';
  }
  if (parkingReport && (currentParkingKey() !== parkingReportKey || graph() !== parkingReportGraph)) {
    parkingReport = null;
    $('parkingFeedback').textContent = 'Parking changed. Validate to refresh compiled configuration.';
  }
  for (const item of [...zones, ...positions]) {
    drawParkingObject(layer, item);
    const entry = document.createElement('div');
    entry.className = 'listItem';
    entry.dataset.id = item.id;
    entry.textContent = item.name + (item.type === 'parking_zone' ? ' (parking zone)' : ' (parking position)');
    entry.tabIndex = 0;
    entry.onclick = () => select(item);
    entry.onkeydown = event => {if (event.key === 'Enter') select(item);};
    $('objectList').append(entry);
  }
  for (const item of parkingPreview) drawParkingObject(layer, item, true);
  for (const bay of parkingReport?.positions || []) {
    if (bay.generated) drawParkingObject(layer, {...bay, type:'parking_position',
      access:{node_id:bay.access_node_id}}, true);
  }
  if (tool === 'parkingZoneAccess' && selected?.type === 'parking_zone') {
    const g = graph(), candidates = parkingPathNodes(selected, g);
    const {x_ft:x, y_ft:y, width_ft:w, height_ft:h} = selected;
    for (const node of g.nodes) {
      if (!candidates.has(node.id) || node.type === 'rack_access' ||
          Math.hypot(Math.max(x-node.x_ft,node.x_ft-x-w,0), Math.max(y-node.y_ft,node.y_ft-y-h,0)) > 20) continue;
      const mark = el('circle',{cx:px(node.x_ft),cy:px(node.y_ft),r:5,fill:'#ffe082',stroke:'#0a2532',
        'data-parking-access-candidate':node.id},layer);
      el('title',{},mark).textContent='Connect parking to this path junction';
    }
  }
  $('commitParkingPreview').disabled = !parkingPreview.length;
  const selectZone = $('parkingWizard').elements.zone;
  const previous = selectZone.value;
  const choices = parkingZoneChoices();
  selectZone.replaceChildren(...choices.map(([id, name]) => new Option(name, id)));
  if (choices.some(([id]) => id === previous)) selectZone.value = previous;
  if (zones.some(zone => zone.enabled !== false && zone.access) && !parkingReport && tool !== 'parkingZoneAccess') {
    clearTimeout(parkingAutoValidation);
    parkingAutoValidation = setTimeout(validateDesignerParking, 300);
  }
}

function pickParkingZoneAccess() {
  if (selected?.type !== 'parking_zone') return;
  setTool('parkingZoneAccess');
  $('parkingFeedback').textContent = 'Click a nearby junction or endpoint on a forklift travel path.';
}

function parkingPathNodes(zone, g) {
  const modes = zone.resource_types || [];
  const aliases = mode => mode === 'picker' ? ['walk','picker','cart'] : [mode];
  const paths = new Map();
  for (const edge of g.edges) {
    if (!edge.path_id || edge.control_group || edge.physical_aisle_id || edge.access) continue;
    if (!modes.every(mode => aliases(mode).some(alias => edge.modes?.includes(alias)))) continue;
    for (const id of [edge.from, edge.to]) {
      if (!paths.has(id)) paths.set(id, edge.path_id);
    }
  }
  return paths;
}

function parkingPathAccess(x, y, zone) {
  const g = graph(), paths = parkingPathNodes(zone, g);
  const matches = g.nodes.filter(node => paths.has(node.id) && node.type !== 'rack_access')
    .map(node => ({node, distance:Math.hypot(node.x_ft-x,node.y_ft-y)}))
    .filter(row => row.distance <= 5)
    .sort((a,b) => a.distance-b.distance || a.node.id.localeCompare(b.node.id));
  const node = matches[0]?.node;
  return node ? {path_id:paths.get(node.id), x_ft:node.x_ft, y_ft:node.y_ft} : null;
}

function addSavedParkingJunctions(segments) {
  for (const zone of model.parking_zones || []) {
    const access = zone.enabled !== false && zone.access;
    if (!access?.path_id) continue;
    const spur = model.paths.find(path => path.id === access.path_id && path.enabled !== false);
    if (!spur || spur.points.length < 2) continue;
    const ends = [spur.points[0], spur.points.at(-1)];
    const anchored = ends.findIndex(([x,y]) => Math.hypot(ft(x)-access.x_ft,ft(y)-access.y_ft) < .01);
    if (anchored < 0) continue;
    const junction = ends[1-anchored];
    if (isNoConnect(junction)) continue;
    // Recover a saved spur touching the interior of exactly one compatible segment.
    const targets = segments.filter(segment => segment.p !== spur && sharedModes(spur,segment.p).length &&
      nearestOnSegment(junction,segment.a,segment.b).d < .0005 &&
      [segment.a,segment.b].every(point => Math.hypot(point[0]-junction[0],point[1]-junction[1]) > .011));
    if (targets.length === 1) targets[0].cuts.push(junction);
  }
}

async function parkingConfiguration(layout, travelGraph, supply) {
  if (!(layout.parking_zones?.length || layout.parking_positions?.length)) return null;
  const response = await fetch('/api/designer/parking/compile', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({layout: {parking_zones: layout.parking_zones, parking_positions: layout.parking_positions,
      paths: layout.paths, traffic_policies: layout.traffic_policies,
      canvas: layout.canvas, racks: layout.racks, walls: layout.walls},
      graph: {nodes: travelGraph.nodes, edges: travelGraph.edges}, supply})
  });
  if (!response.ok) throw new Error('Parking validation failed (HTTP ' + response.status + ')');
  return response.json();
}

async function validateDesignerParking() {
  const layout = model, travelGraph = graph(), key = currentParkingKey();
  const request = ++parkingValidationRequest;
  $('parkingFeedback').textContent = 'Validating parking against the travel network…';
  try {
    const result = await parkingConfiguration(layout, travelGraph, activeWarehouse().supply);
    if (model !== layout || graph() !== travelGraph || currentParkingKey() !== key || request !== parkingValidationRequest) return;
    parkingReport = result;
    parkingReportKey = key;
    parkingReportGraph = travelGraph;
    const lines = [];
    if (result) {
      const s = result.summary;
      lines.push('Authored zones ' + s.authored_zones + ', positions ' + s.authored_positions +
        (s.generated_positions ? ', generated ' + s.generated_positions : ''),
        'Enabled ' + s.enabled_positions + ', valid ' + s.valid_positions + ', connected ' + s.connected_positions,
        'Compiled ' + s.compiled_positions + ', invalid ' + s.invalid_positions +
          ', disconnected ' + s.disconnected_positions + ', overlapping ' + s.overlapping_positions);
      for (const mode of Object.keys(s.capacity)) {
        const capacity = s.executable_capacity?.[mode] || 0, fleet = s.fleet[mode] || 0;
        lines.push(mode + ': capacity ' + s.capacity[mode] + ', executable ' + capacity +
          ', fleet ' + fleet + ', shortage ' + Math.max(0, fleet - capacity));
      }
      for (const item of [...result.zones, ...result.positions]) {
        if (item.errors.length) lines.push(item.id + ': ' + item.errors.join('. '));
      }
      for (const zone of result.zones.filter(item => item.access_node_id || item.connection_errors?.length)) {
        const name = layout.parking_zones.find(item => item.id === zone.id)?.name || zone.id;
        lines.push(`${name} · ${zone.executable_capacity || 0} executable of ${zone.capacity} compiled bays`);
        lines.push(...(zone.connection_errors || []), ...(zone.execution_errors || []));
      }
      for (const bay of result.positions.filter(item => item.node_id && !item.generated)) {
        lines.push((bay.name || bay.id) + ' · ' + bay.node_id + ' → ' + bay.access_node_id);
        const execution = result.execution_validation?.[bay.id];
        if (execution) lines.push(...execution.errors, ...Object.values(execution.mode_errors).flat());
      }
    } else lines.push('No authored parking zones or positions.');
    $('parkingFeedback').replaceChildren(...lines.map(line => {
      const div = document.createElement('div');
      div.textContent = line;
      return div;
    }));
    render();
    showProps();
  } catch (error) {
    if (request === parkingValidationRequest && model === layout) $('parkingFeedback').textContent = error.message;
  }
}

function initializeParkingZoneDrawing() {
  let drawing = null;
  const stop = event => {
    event.preventDefault();
    event.stopImmediatePropagation();
  };
  const cancel = () => {
    if (!drawing) return;
    const {pointer, preview} = drawing;
    drawing = null;
    preview.remove();
    if (svg.hasPointerCapture(pointer)) svg.releasePointerCapture(pointer);
  };
  svg.addEventListener('pointerdown', event => {
    if (tool !== 'parkingZone' || spacePan || !event.isPrimary || event.button !== 0) return;
    cancel();
    stop(event);
    const [x, y] = pt(event);
    const preview = el('rect', {'data-parking-zone-preview': '', x, y, width: 0, height: 0,
      fill: '#176047', 'fill-opacity': .25, stroke: '#63e6a4', 'stroke-dasharray': '5 3',
      'vector-effect': 'non-scaling-stroke', 'pointer-events': 'none'}, $('parkingLayer'));
    drawing = {pointer: event.pointerId, layout: model, x, y, preview,
      clientX: event.clientX, clientY: event.clientY};
    svg.setPointerCapture(event.pointerId);
  }, true);
  const bounds = event => {
    const [x, y] = pt(event);
    return {x: Math.min(x, drawing.x), y: Math.min(y, drawing.y),
      width: Math.abs(x - drawing.x), height: Math.abs(y - drawing.y)};
  };
  svg.addEventListener('pointermove', event => {
    if (event.pointerId !== drawing?.pointer) return;
    if (tool !== 'parkingZone' || drawing.layout !== model) {cancel(); return;}
    stop(event);
    if (!drawing.preview.isConnected) $('parkingLayer').append(drawing.preview);
    for (const [key, value] of Object.entries(bounds(event))) drawing.preview.setAttribute(key, value);
  }, true);
  svg.addEventListener('pointerup', event => {
    if (event.pointerId !== drawing?.pointer) return;
    stop(event);
    const valid = tool === 'parkingZone' && drawing.layout === model &&
      Math.abs(event.clientX - drawing.clientX) >= 3 && Math.abs(event.clientY - drawing.clientY) >= 3;
    const {x, y, width, height} = bounds(event);
    cancel();
    if (!valid) return;
    snapshot(false);
    const zones = model.parking_zones ||= [];
    const zone = {id: uid('parkzone'), type: 'parking_zone', name: 'Parking zone ' + (zones.length + 1),
      x_ft: ft(x), y_ft: ft(y), width_ft: ft(width), height_ft: ft(height),
      resource_types: ['forklift'], enabled: true};
    zones.push(zone);
    parkingChanges();
    select(zone);
    $('parkingFeedback').textContent = 'Choose Connect to path to lay out bays from one entrance.';
  }, true);
  for (const type of ['pointercancel', 'lostpointercapture']) {
    svg.addEventListener(type, event => {if (event.pointerId === drawing?.pointer) cancel();});
  }
  window.addEventListener('keydown', event => {if (event.key === 'Escape') cancel();});
}

function initializeParkingDesigner() {
  initializeParkingZoneDrawing();
  $('parkingIdleStrategy').onchange = event => {
    activeWarehouse().supply.parking_idle_strategy = event.target.value;
    parkingChanges();
  };
  $('placeParkingPosition').onclick = () => setTool('parkingPosition');
  $('placeParkingZone').onclick = () => setTool('parkingZone');
  $('drawParkingAccessPath').onclick = () => {
    if (endpointConnectMode || manualConnectPhase !== 'idle') cancelManualConnect();
    document.querySelector('[data-pathmode="forklift"]').click();
  };
  $('connectParkingZone').onclick = pickParkingZoneAccess;
  $('compileParking').onclick = validateDesignerParking;
  $('parkingWizard').onsubmit = event => {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const angle = +fields.get('angle'), radians = angle * Math.PI / 180;
    const pitch = +fields.get('width') + +fields.get('spacing');
    parkingPreviewLayout = model;
    parkingPreview = Array.from({length: +fields.get('count')}, (_, i) =>
      newParkingBay(+fields.get('x') - i * pitch * Math.sin(radians),
        +fields.get('y') + i * pitch * Math.cos(radians), {
          length_ft: +fields.get('length'), width_ft: +fields.get('width'), orientation_deg: angle,
          name: 'Parking ' + ((model.parking_positions?.length || 0) + i + 1),
          zone_id: fields.get('zone') || null, resource_types: [fields.get('mode')],
          access: {node_id: fields.get('node').trim()}
        }));
    renderParking();
  };
  $('parkingWizard').oninput = () => {
    parkingPreview = [];
    $('parkingLayer').querySelectorAll('[data-parking-preview="true"]').forEach(mark => mark.remove());
    $('commitParkingPreview').disabled = true;
  };
  $('commitParkingPreview').onclick = () => {
    if (parkingPreviewLayout !== model || !parkingPreview.length) return;
    snapshot(false);
    (model.parking_positions ||= []).push(...parkingPreview);
    const first = parkingPreview[0];
    parkingPreview = [];
    parkingChanges();
    select(first);
  };
  svg.addEventListener('click', event => {
    if (event.button !== 0 || !['parkingPosition', 'parkingZone', 'parkingAccess', 'parkingZoneAccess'].includes(tool)) return;
    event.stopImmediatePropagation();
    if (tool === 'parkingZone') return;
    const [x, y] = pt(event).map(ft);
    if (tool === 'parkingZoneAccess') {
      if (selected?.type !== 'parking_zone') return;
      const access = parkingPathAccess(x, y, selected);
      if (!access) {
        $('parkingFeedback').textContent = 'No eligible junction within 5 ft of that click. Click a path endpoint or junction.';
        return;
      }
      snapshot(false);
      selected.access = access;
      parkingChanges();
      setTool('select');
      showProps();
      clearTimeout(parkingAutoValidation);
      void validateDesignerParking();
      return;
    }
    if (tool === 'parkingAccess' && selected?.type !== 'parking_position') return;
    snapshot(false);
    let item;
    if (tool === 'parkingPosition') {
      item = newParkingBay(x, y);
      (model.parking_positions ||= []).push(item);
    } else {
      item = selected;
      item.access = {x_ft: x, y_ft: y};
    }
    parkingChanges();
    setTool('select');
    select(item);
  }, true);
}
