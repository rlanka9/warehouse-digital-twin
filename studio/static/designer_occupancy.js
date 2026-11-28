const occupancyModes = ['EXCLUSIVE_SINGLE_VEHICLE', 'SAME_DIRECTION_FOLLOWING', 'DIRECTIONAL_LANES'];
const profileFields = {
  length_ft:'Length (ft)', width_ft:'Width (ft)', front_overhang_ft:'Front overhang (ft)',
  rear_overhang_ft:'Rear overhang (ft)', loaded_front_ft:'Loaded front reach (ft)',
  loaded_rear_ft:'Loaded rear reach (ft)', loaded_width_ft:'Loaded width (ft)',
  max_speed_ft_s:'Maximum speed (ft/s)', accel_ft_s2:'Acceleration (ft/s²)',
  service_decel_ft_s2:'Service deceleration (ft/s²)', turn_speed_ft_s:'Turning speed (ft/s)',
  response_delay_s:'Response delay (s)', minimum_clearance_ft:'Minimum clearance (ft)'
};
const envelopeFields = ['front_overhang_ft', 'rear_overhang_ft', 'loaded_front_ft',
  'loaded_rear_ft', 'loaded_width_ft'];
let occupancyForm, profileForm;
let designerFollowingRequest = 0;
let designerFollowingTimer;
let syncOpenPhysicalProfile;

function scheduleDesignerFollowing() {
  syncOpenPhysicalProfile?.();
  if (!$('designerFollowingReport')) return;
  clearTimeout(designerFollowingTimer);
  designerFollowingTimer = setTimeout(refreshDesignerFollowing, 250);
}

async function refreshDesignerFollowing() {
  const panel = $('designerFollowingReport');
  const warehouse = activeWarehouse();
  const request = ++designerFollowingRequest;
  const layout = warehouse.layout;
  if (!layout.paths.some(path => path.occupancy?.mode === occupancyModes[1] || path.network_role === 'aisle_approach')) {
    renderFollowingReport(panel, {paths:[]});
    return;
  }
  panel.textContent = 'Validating following activation against the travel network…';
  try {
    const travelGraph = graph();
    const response = await fetch('/api/designer/following/preview', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body:JSON.stringify({package:{
        schema:'warehouse-simulation-runtime-v3', warehouse_id:warehouse.id,
        warehouse_name:warehouse.name, project_id:project.id, project_revision:projectRevision,
        supply:warehouse.supply, demand:warehouse.demand,
        layout:{paths:layout.paths, racks:layout.racks, traffic_policies:layout.traffic_policies,
          traffic_policy_points:layout.traffic_policy_points, travel_graph:travelGraph}
      }})
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || 'Following validation failed');
    if (request === designerFollowingRequest && activeWarehouse() === warehouse) {
      renderFollowingReport(panel, result, result.live);
      panel.querySelector('details').open = true;
    }
  } catch (error) {
    if (request === designerFollowingRequest && activeWarehouse() === warehouse) panel.textContent = error.message;
  }
}

function configurationField(form, key, title, options) {
  const label = document.createElement('label');
  label.textContent = title;
  const field = document.createElement(options ? 'select' : 'input');
  field.name = key;
  if (options) for (const option of options) field.add(new Option(option, option));
  if (key.endsWith('_ft') || key.endsWith('_s') || key.endsWith('_s2')) {
    field.type = 'number';
    field.step = 'any';
    field.min = '0';
  }
  label.append(field);
  form.append(label);
  return field;
}

function configurationValues(form, fields) {
  return Object.fromEntries(fields.map(name => {
    const field = form.elements.namedItem(name);
    return [name, field.type === 'number' ? (field.value === '' ? null : field.valueAsNumber) : field.value.trim()];
  }));
}

function initializePhysicalConfiguration() {
  function section(parent, title) {
    const details = document.createElement('details');
    const summary = document.createElement('summary');
    summary.textContent = title;
    details.append(summary);
    const form = document.createElement('form');
    details.append(form);
    parent.append(details);
    return form;
  }
  profileForm = section($('saveSupplyBtn').parentElement, 'Physical resource profiles');
  const reportButton = document.createElement('button');
  reportButton.type = 'button';
  reportButton.id = 'validateFollowing';
  reportButton.textContent = 'Check following activation';
  reportButton.onclick = refreshDesignerFollowing;
  const reportPanel = document.createElement('div');
  reportPanel.id = 'designerFollowingReport';
  reportPanel.setAttribute('aria-live', 'polite');
  profileForm.parentElement.before(reportButton, reportPanel);
  profileForm.id = 'physicalProfileForm';
  const profileId = configurationField(profileForm, 'profile_id', 'Stable profile ID');
  profileId.value = 'forklift';
  configurationField(profileForm, 'profile_name', 'Profile name');
  configurationField(profileForm, 'travel_mode', 'Travel mode', ['forklift','picker','amr','agv','conveyor']);
  const useProfile = configurationField(profileForm, 'use_profile', 'Use for this travel mode');
  useProfile.type = 'checkbox';
  const dimensions = configurationField(profileForm, 'envelope_model', 'Vehicle dimensions',
    ['centered_maximum', 'custom']);
  dimensions.options[0].text = 'Length and width';
  dimensions.options[1].text = 'Separate front, rear and loaded dimensions';
  for (const [key, label] of Object.entries(profileFields)) {
    const input = configurationField(profileForm, key, label);
    if (key === 'length_ft' || key === 'width_ft') {
      const caption = document.createElement('span');
      caption.textContent = label;
      input.parentElement.replaceChildren(caption, input);
    }
  }
  const help = document.createElement('p');
  dimensions.parentElement.after(help);
  const validation = document.createElement('div');
  validation.id = 'physicalProfileValidation';
  validation.setAttribute('role', 'status');
  profileForm.append(validation);
  const saveProfile = document.createElement('button');
  saveProfile.textContent = 'Save physical profile';
  profileForm.append(saveProfile);
  profileForm.noValidate = true;
  const fields = Object.keys(profileFields);
  const field = name => profileForm.elements.namedItem(name);
  let validationTimer, validationRequest = 0;

  function updateEnvelopeForm() {
    const centered = dimensions.value === 'centered_maximum';
    for (const key of envelopeFields) field(key).parentElement.hidden = centered;
    field('length_ft').parentElement.firstChild.textContent = centered ? 'Maximum length with load (ft)' : 'Unloaded length (ft)';
    field('width_ft').parentElement.firstChild.textContent = centered ? 'Maximum width with load (ft)' : 'Unloaded width (ft)';
    help.textContent = centered
      ? 'Enter the largest length and width across loaded and unloaded use. The travel point is the center of that rectangle.'
      : 'Measure front and rear reaches from the same travel point, including the load where applicable.';
  }

  function showValidation(result, message) {
    validation.replaceChildren();
    for (const key of fields) {
      field(key).removeAttribute('aria-invalid');
      field(key).removeAttribute('aria-describedby');
      field(key).placeholder = '';
    }
    const status = document.createElement('strong');
    status.textContent = message || (result.issues.length ? 'Correct the highlighted fields before saving.' :
      result.missing.length ? 'Incomplete profile. Saving is allowed. Following requires these fields.' :
      'Physical profile passed validation.');
    status.className = result?.issues?.length ? 'err' : '';
    validation.append(status);
    if (!result) return;
    const issues = [...result.issues, ...result.missing.map(key => ({
      fields:[key], message:'Required for following: ' + profileFields[key], missing:true
    }))];
    if (issues.length) {
      const list = document.createElement('ul');
      for (const [index, issue] of issues.entries()) {
        const item = document.createElement('li');
        item.id = 'physical-profile-issue-' + index;
        item.textContent = issue.message;
        list.append(item);
        for (const key of issue.fields) {
          const input = field(key);
          const refs = input.getAttribute('aria-describedby');
          input.setAttribute('aria-describedby', refs ? refs + ' ' + item.id : item.id);
          if (!issue.missing) input.setAttribute('aria-invalid', 'true');
        }
      }
      validation.append(list);
    }
    for (const key of fields) {
      if (!field(key).value && result[key] != null) field(key).placeholder = 'Supply default ' + result[key];
    }
  }

  function draftProfile() {
    const centered = dimensions.value === 'centered_maximum';
    const visibleFields = centered ? fields.filter(key => !envelopeFields.includes(key)) : fields;
    const values = configurationValues(profileForm, visibleFields);
    for (const key of visibleFields) if (field(key).validity.badInput) values[key] = 'invalid';
    return {...values, envelope_model:dimensions.value, name:field('profile_name').value.trim(),
      travel_mode:field('travel_mode').value};
  }

  async function validateProfile(warehouse, id, draft, request) {
    try {
      const response = await fetch('/api/designer/physical-profile/validate?profile_id='+encodeURIComponent(id), {
        method:'POST', headers:{'Content-Type':'application/json'},
        body:JSON.stringify({...warehouse.supply, physical_profiles:{[id]:draft}})
      });
      if (!response.ok) throw new Error('Profile validation is unavailable. Try again before saving.');
      const result = await response.json();
      if (request !== validationRequest || activeWarehouse() !== warehouse || profileId.value.trim() !== id) return null;
      showValidation(result);
      return result;
    } catch (error) {
      if (request === validationRequest && activeWarehouse() === warehouse) showValidation(null, error.message);
      return null;
    }
  }

  function scheduleProfileValidation() {
    clearTimeout(validationTimer);
    const request = ++validationRequest;
    const id = profileId.value.trim();
    if (!id) {
      showValidation(null, 'Enter a stable profile ID.');
      return;
    }
    const warehouse = activeWarehouse(), draft = draftProfile();
    showValidation(null, 'Checking physical profile…');
    validationTimer = setTimeout(() => validateProfile(warehouse, id, draft, request), 200);
  }

  let loadedWarehouse;
  function loadProfile() {
    loadedWarehouse = activeWarehouse();
    const supply = loadedWarehouse.supply;
    const profile = supply.physical_profiles?.[profileId.value.trim()] || {};
    for (const key of fields) field(key).value = profile[key] ?? '';
    dimensions.value = profile.envelope_model || (envelopeFields.some(key => profile[key] != null) ? 'custom' : 'centered_maximum');
    updateEnvelopeForm();
    field('profile_name').value = profile.name || '';
    field('travel_mode').value = profile.travel_mode || 'forklift';
    useProfile.checked = supply.profile_by_mode?.[profile.travel_mode || 'forklift'] === profileId.value.trim();
    scheduleProfileValidation();
  }
  profileId.required = true;
  profileId.onchange = loadProfile;
  const profileDetails = profileForm.parentElement;
  profileDetails.querySelector('summary').addEventListener('click', () => {
    if (!profileDetails.open) loadProfile();
  });
  syncOpenPhysicalProfile = () => {
    if (profileDetails.open && activeWarehouse() !== loadedWarehouse) loadProfile();
  };
  $('warehouseSelect').addEventListener('change', loadProfile);
  profileForm.addEventListener('input', event => {
    if (event.target !== profileId) {
      if (event.target === dimensions) {
        // A maximum operating dimension is a different measurement from an unloaded one.
        field('length_ft').value = '';
        field('width_ft').value = '';
        updateEnvelopeForm();
      }
      scheduleProfileValidation();
      return;
    }
    clearTimeout(validationTimer);
    ++validationRequest;
  });
  profileForm.onsubmit = async event => {
    event.preventDefault();
    const id = profileId.value.trim();
    if (!id) {
      showValidation(null, 'Enter a stable profile ID.');
      profileId.focus();
      return;
    }
    clearTimeout(validationTimer);
    const warehouse = activeWarehouse(), draft = draftProfile(), request = ++validationRequest;
    showValidation(null, 'Checking physical profile…');
    const result = await validateProfile(warehouse, id, draft, request);
    if (!result) return;
    if (result.issues.length) {
      field(result.issues[0].fields[0]).focus();
      return;
    }
    const supply = warehouse.supply;
    supply.physical_profiles = {...supply.physical_profiles, [id]:draft};
    supply.profile_by_mode = Object.fromEntries(Object.entries(supply.profile_by_mode || {}).filter(([, value])=>value!==id));
    if (useProfile.checked) supply.profile_by_mode[draft.travel_mode] = id;
    markDirty();
    if (warehouse.layout.paths.some(path => path.occupancy?.mode === occupancyModes[1])) void refreshDesignerFollowing();
  };
  occupancyForm = section($('pathProps'), 'Path occupancy · runtime validates following');
  occupancyForm.id = 'pathOccupancyForm';
  configurationField(occupancyForm, 'mode', 'Authored mode', occupancyModes);
  configurationField(occupancyForm, 'directions', 'Permitted directions', ['both','forward','reverse']);
  configurationField(occupancyForm, 'resource_types', 'Permitted profile IDs (comma-separated)');
  configurationField(occupancyForm, 'clearance_ft', 'Minimum clearance override (ft)');
  configurationField(occupancyForm, 'corridor_width_ft', 'Known corridor width (ft)');
  configurationField(occupancyForm, 'max_speed_ft_s', 'Maximum speed (ft/s)');
  configurationField(occupancyForm, 'enabled', 'Enabled').type = 'checkbox';
  const saveOccupancy = document.createElement('button');
  saveOccupancy.textContent = 'Save path occupancy';
  occupancyForm.append(saveOccupancy);
  occupancyForm.onsubmit = event => {
    event.preventDefault();
    if (!model.paths.includes(selected)) return;
    const values = configurationValues(occupancyForm,
      ['mode','directions','resource_types','clearance_ft','corridor_width_ft','max_speed_ft_s']);
    snapshot(false);
    selected.occupancy = {...values, resource_types:values.resource_types.split(',').map(id=>id.trim()).filter(Boolean),
      enabled:occupancyForm.elements.namedItem('enabled').checked};
    invalidateNetworkCache();
    markDirty();
    void refreshDesignerFollowing();
  };
}

function showOccupancyEditor() {
  if (!occupancyForm) return;
  const path = model.paths.includes(selected) && !subselected ? selected : null;
  occupancyForm.parentElement.hidden = !path;
  if (!path) return;
  const policy = path.occupancy || {};
  for (const name of ['mode','directions','resource_types','clearance_ft','corridor_width_ft','max_speed_ft_s']) {
    const defaults = {mode:occupancyModes[0], directions:path.direction || 'both', resource_types:['forklift'], corridor_width_ft:path.width_ft};
    occupancyForm.elements.namedItem(name).value = policy[name] ?? defaults[name] ?? '';
  }
  occupancyForm.elements.namedItem('enabled').checked = policy.enabled !== false;
}
