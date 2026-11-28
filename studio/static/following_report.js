/* Shared Designer and Simulation view of the backend's activation decisions. */
function renderFollowingReport(container, report, live, identityStatus = '', map = null) {
  const paths = report?.paths || [];
  const current = live ? (live.following || live) : null;
  const definitions = report?.following || {};
  const edges = current?.edges || definitions.edges || {};
  const groups = new Map(paths.map(path => [path.id, []]));
  for (const [id, edge] of Object.entries(edges)) {
    const group = groups.get(edge.path_id);
    if (group) group.push([id, edge]);
  }
  const fallback = new Set(Object.values(edges).filter(edge => edge.enforced !== 'SAME_DIRECTION_FOLLOWING')
    .map(edge => edge.segment_id));
  const approaches = current?.aisle_approaches || definitions.aisle_approaches || {};
  const approachErrors = current?.aisle_approach_errors || definitions.aisle_approach_errors || {};
  const unmapped = paths.filter(path => !groups.get(path.id).length).length;
  const details = document.createElement('details');
  const focused = container.contains(document.activeElement) ? document.activeElement.dataset.followingMapKey : null;
  const mapButtons = new Map();
  details.open = container.querySelector('details')?.open || false;
  const summary = document.createElement('summary');
  summary.textContent = !paths.length ? 'Following activation · no configured following paths' :
    fallback.size || unmapped ? `Following activation warning · ${fallback.size} exclusive segments, ${unmapped} unmapped paths` :
      'Following activation · configured segments validated';
  summary.className = fallback.size || unmapped ? 'err' : '';
  if (Object.keys(approachErrors).length) {
    summary.textContent += ' · aisle approach needs review';
    summary.className = 'err';
  }
  details.append(summary);
  const line = (parent, value) => {
    const row = document.createElement('div');
    row.textContent = value;
    parent.append(row);
  };
  function mapButton(parent, key, label, select) {
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = label;
    button.dataset.followingMapKey = key;
    button.setAttribute('aria-pressed', String(map.selectedKey === key));
    button.onclick = () => {
      const selected = select();
      for (const [id, item] of mapButtons) item.setAttribute('aria-pressed', String(id === selected));
    };
    parent.append(button);
    mapButtons.set(key, button);
  }
  if (identityStatus) line(details, identityStatus);
  if (!current) line(details, 'Validation preview. Live occupancy and movement authority require a matching Simulation session.');
  if (live?.time_min != null) line(details, `DES snapshot at ${Number(live.time_min).toFixed(3)} simulation minutes`);
  for (const [id, approach] of Object.entries(approaches)) {
    line(details, approach.path+' · validated off-corridor aisle holding point');
    if (map) mapButton(details, 'holding:'+id, 'Show '+approach.path+' holding point',
                       () => map.selectHolding(id, approach));
  }
  for (const error of Object.values(approachErrors)) line(details, error.path+' · '+error.reason);
  for (const [worker, hold] of Object.entries(current?.waiting || {})) {
    if (hold.holding_path) line(details, worker+' waiting for '+hold.aisle_name+' to clear at '+hold.holding_path);
  }
  for (const path of paths) {
    const pathSection = document.createElement('details');
    const previous = [...container.querySelectorAll('[data-following-path]')].find(node => node.dataset.followingPath === path.id);
    pathSection.open = previous?.open || false;
    pathSection.dataset.followingPath = path.id;
    const title = document.createElement('summary');
    const members = groups.get(path.id);
    title.textContent = `${path.name} (${path.id}) · ${members.length} directed edges`;
    pathSection.append(title);
    if (map) mapButton(pathSection, 'path:' + path.id, 'Show entire ' + path.name,
                       () => map.select(path));
    line(pathSection, `Authored ${path.policy.mode} · ${path.policy.directions || 'direction unspecified'} · permitted profiles ${path.policy.resource_types?.join(', ') || 'none'}`);
    line(pathSection, 'Routing edges inherit this path policy, with any configured segment overrides. Protected junctions can limit following.');
    const graphWidths = [...new Set(members.map(([, edge]) => edge.graph_width_ft).filter(value => value != null))];
    line(pathSection, `Declared width ${path.policy.corridor_width_ft ?? 'unspecified'} ft · graph widths ${graphWidths.length ? graphWidths.join(', ') + ' ft' : 'unspecified'} · maximum speed ${path.policy.max_speed_ft_s ?? 'unspecified'} ft/s`);
    if (path.policy.corridor_width_ft != null && graphWidths.some(width => width !== path.policy.corridor_width_ft)) {
      line(pathSection, 'Verify the declared corridor width against the graph and the measured aisle.');
    }
    if (!members.length) line(pathSection, 'No graph segments resolved for this path. Compile the travel network and check that the path is enabled.');
    const profiles = current?.profiles || definitions.profiles || {};
    const assigned = [...new Set(members.flatMap(([, edge]) => Object.values(edge.assigned_profiles || {})))];
    for (const id of new Set([...(path.policy.resource_types || []), ...assigned])) {
      const profile = profiles[id];
      line(pathSection, `Profile ${id}${assigned.includes(id) ? ' (selected for fleet)' : ''} · ${profile?.authored === false ? 'Create an authored physical profile. ' : ''}${profile?.missing?.length ? 'Missing ' + profile.missing.join(', ') : profile ? 'Required fields present' : 'Create or assign this physical profile'}`);
      if (profile?.errors?.length) line(pathSection, profile.errors.join(' · '));
    }
    for (const [id, edge] of members) {
      if (map) mapButton(pathSection, 'edge:' + id, map.edgeLabel(id, edge), () => map.select(path, id, edge));
      line(pathSection, `${edge.segment_id} · ${id} ${edge.from} → ${edge.to} · compiled ${edge.compiled} · ${current ? 'enforced' : 'predicted'} ${edge.enforced}`);
      const reasons = [...(edge.errors || []), edge.activation_rejection].filter(Boolean);
      if (edge.enforced !== 'SAME_DIRECTION_FOLLOWING') {
        line(pathSection, reasons.join(' · ') || (path.policy.enabled === false ?
          'Enable following in the path occupancy settings.' : 'Review the compiled path and assigned profiles.'));
      }
      if (current && edge.occupants?.length) {
        line(pathSection, `Occupants ${edge.occupants.join(', ')} · direction ${edge.direction || 'unavailable'}`);
      }
      if (current && edge.blocked_by) line(pathSection, `Blocked by ${edge.blocked_by} · ${edge.blocking_rule}`);
    }
    const segments = new Set(members.map(([, edge]) => edge.segment_id));
    const corridors = new Set(members.map(([, edge]) => edge.corridor_id).filter(Boolean));
    for (const [worker, hold] of Object.entries(current?.waiting || {})) {
      if (!segments.has(hold.segment_id) && !corridors.has(hold.corridor_id)) continue;
      line(pathSection, `${worker} waiting ${Number(hold.elapsed_seconds).toFixed(1)} s · ${hold.blocking_rule || hold.reason || 'reservation'} · blocker ${hold.current_owner || hold.leader_id || 'unavailable'}`);
    }
    for (const [worker, grant] of Object.entries(current?.authorities || {})) {
      if (corridors.has(grant.corridor_id)) line(pathSection, `${worker} · authority ${Number(grant.authority_ft).toFixed(1)} ft · stopping space ${Number(grant.stopping_space_ft).toFixed(1)} ft`);
    }
    details.append(pathSection);
  }
  container.replaceChildren(details);
  if (focused) mapButtons.get(focused)?.focus({preventScroll:true});
}
