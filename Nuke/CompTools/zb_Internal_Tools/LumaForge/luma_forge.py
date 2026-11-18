import nuke
import re
import os

# --- Configuration & Constants ---
IGNORED_LAYERS = {
    'rgba', 'rgb', 'alpha', 'depth', 'motion', 'forward', 'backward', 
    'n', 'p', 'uv', 'st', 'id', 'cryptomatte', 'deep', 'index'
}

CORE_LIGHT_AOVS = {
    'emission', 'subsurface', 'directvolume', 'indirectvolume',
    'diffcol', 'diffdir', 'diffind', 'directspec', 'indirectspec',
    'glossytransmission', 'directglossyreflection', 'indirectglossyreflection'
}

KNOB_CHANGED_CALLBACK = """
n = nuke.thisNode()
k = nuke.thisKnob()
if k and k.name().endswith('_solo'):
    any_solo = False
    for knob_name in n.knobs():
        if knob_name.endswith('_solo') and n[knob_name].value():
            any_solo = True
            break
    if n.knob('any_solo_active'):
        n['any_solo_active'].setValue(1 if any_solo else 0)
"""


def natural_sort_key(s):
    """Sort strings containing numbers naturally (e.g. multi2 before multi10)."""
    return [int(text) if text.isdigit() else text.lower() for text in re.split(r'(\d+)', s)]


def get_aov_layers(node):
    """
    Analyzes available channels from a Nuke node (such as AOV Alloy output)
    and classifies them into structured lighting and multilight categories.
    """
    if not node:
        return {}
        
    channels = node.channels()
    unique_layers = sorted(list(set([c.split('.')[0] for c in channels if '.' in c])), key=natural_sort_key)
    
    categorized = {
        'Multilights': [],
        'Diffuse': [],
        'Spec': [],
        'SSS': [],
        'Transmission': [],
        'Core AOVs': []
    }
    
    for layer in unique_layers:
        lower = layer.lower()
        if lower in IGNORED_LAYERS or any(lower.startswith(pref) for pref in ('crypto', 'deep', 'index', 'id_')):
            continue
            
        # Classify by known prefixes or naming conventions
        if lower.startswith('diffmulti') or (lower.startswith('diff_') and 'multi' in lower):
            categorized['Diffuse'].append(layer)
        elif lower.startswith('specmulti') or (lower.startswith('spec_') and 'multi' in lower):
            categorized['Spec'].append(layer)
        elif lower.startswith('sssmulti') or (lower.startswith('sss_') and 'multi' in lower):
            categorized['SSS'].append(layer)
        elif lower.startswith('transmulti') or lower.startswith('transmissionmulti'):
            categorized['Transmission'].append(layer)
        elif lower.startswith('multi') or 'light' in lower or 'lgt' in lower:
            categorized['Multilights'].append(layer)
        elif lower in CORE_LIGHT_AOVS:
            categorized['Core AOVs'].append(layer)
        else:
            # Check if layer contains valid rgb/rgba components before classifying as general Core AOV
            has_rgb = any(f"{layer}.{c}" in channels for c in ('red', 'r', 'R', 'green', 'g', 'G', 'blue', 'b', 'B'))
            if has_rgb:
                categorized['Core AOVs'].append(layer)
                
    # Remove empty categories
    return {k: v for k, v in categorized.items() if v}


def get_subcomponent_index(layer_name):
    """Extracts multilight numeric index or identifier suffix for hierarchical linking."""
    match = re.search(r'(\d+)$', layer_name)
    if match:
        return match.group(1)
    # Return stripped prefix if non-numeric suffix
    for pref in ('diffmulti', 'specmulti', 'sssmulti', 'transmulti', 'transmissionmulti', 'multi'):
        if layer_name.lower().startswith(pref):
            return layer_name[len(pref):]
    return layer_name


def create_link_knob(knob_name, label, target_node, target_knob_name):
    """Creates a Link_Knob safely across different Nuke API implementations."""
    link = nuke.Link_Knob(knob_name, label)
    try:
        link.makeLink(target_node.name(), target_knob_name)
    except AttributeError:
        link.setLink(f"{target_node.name()}.{target_knob_name}")
    return link


def clear_all_toggles(mode='solo'):
    """Called by UI header buttons to globally clear Mute, Solo, or Disable CC states."""
    node = nuke.thisNode()
    suffix = f"_{mode}"
    for k_name in node.knobs():
        if k_name.endswith(suffix):
            node[k_name].setValue(False)
            
    if mode == 'solo' and node.knob('any_solo_active'):
        node['any_solo_active'].setValue(0)


def clean_group_knobs(grp):
    """Removes dynamically generated UI controls from Group while retaining core settings."""
    keep_knobs = set(nuke.Node('Group').knobs().keys())
    keep_knobs.update([
        'xpos', 'ypos', 'label', 'name', 'tile_color', 'note_font', 'note_font_size', 
        'note_font_color', 'indicators', 'hide_input', 'cached', 'postage_stamp', 
        'postage_stamp_frame', 'disable', 'dope_sheet', 'maskFromFlag', 'maskChannelInput', 
        'inject', 'uninvert', 'knobChanged', 'onCreate'
    ])
    for k_name in list(grp.knobs().keys()):
        if k_name not in keep_knobs:
            try:
                grp.removeKnob(grp.knob(k_name))
            except:
                pass


def setup_standby_node(grp):
    """
    Configures an initial standby/dummy Group node with a prominent Build button
    when created without a connected or valid AOV Alloy stream.
    """
    # Create pass-through internal pipe so DAG connectivity remains undamaged
    grp.begin()
    for n in nuke.allNodes():
        if n.name() != 'Output':
            nuke.delete(n)
    output_node = nuke.toNode('Output')
    if not output_node:
        output_node = nuke.createNode('Output', 'name Output', inpanel=False)
    in_node = nuke.createNode('Input', 'name Input1', inpanel=False)
    in_node.setXYpos(0, 0)
    output_node.setInput(0, in_node)
    output_node.setXYpos(0, 200)
    grp.end()
    
    # Setup Standby UI
    clean_group_knobs(grp)
    
    master_tab = nuke.Tab_Knob('LumaForge', 'LumaForge')
    grp.addKnob(master_tab)
    
    status_msg = (
        "<b>Status:</b> <font color='#ff9900'>Standby / Unbuilt</font><br>"
        "Connect an <b>AOV Alloy</b> or multi-channel Read node to Input 0, then click Build below."
    )
    lbl_status = nuke.Text_Knob('lf_status', '', status_msg)
    lbl_status.setFlag(nuke.STARTLINE)
    grp.addKnob(lbl_status)
    
    grp.addKnob(nuke.Text_Knob('div_build', '', ''))
    
    btn_build = nuke.PyScript_Knob(
        'btn_build_standby', 
        '<b><font color="#00ff55">Build from Connected AOV Alloy</font></b>', 
        "import luma_forge\nluma_forge.rebuild_from_input()"
    )
    btn_build.setFlag(nuke.STARTLINE)
    btn_build.setTooltip("Scan connected input node for lighting AOVs and construct dynamic grading network.")
    grp.addKnob(btn_build)
    
    grp.addKnob(nuke.Text_Knob('div_foot_standby', '', '<br><font color="#8a8a8a">LumaForge Dynamic Engine v1.0'))


def rebuild_from_input():
    """Callback triggered from the UI Build / Rebuild buttons on LumaForge."""
    node = nuke.thisNode()
    build_luma_forge(existing_group=node)


def build_luma_forge(existing_group=None):
    """
    Main engine function: builds or rebuilds the dynamic LumaForge Group node
    according to active incoming AOV channels, utilizing a ProgressTask to prevent GUI freezing.
    """
    if existing_group:
        grp = existing_group
    else:
        # Check selected node in DAG to auto-connect Input 0
        sel = nuke.selectedNodes()
        input_node = sel[0] if sel else None
        
        # Deselect all before creating group to prevent accidental routing
        for n in nuke.allNodes():
            n.setSelected(False)
            
        grp = nuke.createNode('Group', 'name LumaForge tile_color 0x80d5ffff', inpanel=False)
        if input_node:
            grp.setInput(0, input_node)
            
    # Check connected input stream for compatible AOV lighting channels
    input_node = grp.input(0)
    layers_dict = get_aov_layers(input_node)
    total_layers = sum(len(v) for v in layers_dict.values())
    
    # Fallback to Standby/Dummy Mode if no input connected or no lighting layers discovered
    if not input_node or total_layers == 0:
        setup_standby_node(grp)
        if existing_group:
            nuke.message("Could not discover valid lighting or multilight AOV layers in connected input! LumaForge remains in Standby mode.")
        return
        
    # --- Initialize Progress Task to prevent Nuke GUI freezing ---
    task = None
    try:
        task = nuke.ProgressTask("Building LumaForge Network...")
        task.setMessage("Cleaning group contents and evaluating channels...")
        task.setProgress(5)
    except:
        pass
        
    # --- Clean Group Content ---
    grp.begin()
    for n in nuke.allNodes():
        if n.name() != 'Output':
            nuke.delete(n)
            
    output_node = nuke.toNode('Output')
    if not output_node:
        output_node = nuke.createNode('Output', 'name Output', inpanel=False)
    output_node.setXYpos(0, 1000)
    
    # Create internal Input node
    in_node = nuke.createNode('Input', 'name Input1', inpanel=False)
    in_node.setXYpos(0, 0)
    grp.end()
    
    # --- Clean old dynamically created knobs on Group ---
    clean_group_knobs(grp)
    
    # --- Setup Master LumaForge UI Tab ---
    master_tab = nuke.Tab_Knob('LumaForge', 'LumaForge')
    grp.addKnob(master_tab)
    
    info_str = f"<b>Detected Light AOVs:</b> {total_layers}<br><b>Mode:</b> Strictly RGB Output (Optimized)"
    lbl_info = nuke.Text_Knob('lf_info', '', info_str)
    lbl_info.setFlag(nuke.STARTLINE)
    grp.addKnob(lbl_info)
    
    grp.addKnob(nuke.Text_Knob('div_master', '', ''))
    
    btn_rebuild = nuke.PyScript_Knob('btn_rebuild', '<b>Rebuild from Input</b>', "import luma_forge\nluma_forge.rebuild_from_input()")
    btn_rebuild.setFlag(nuke.STARTLINE)
    btn_rebuild.setTooltip("Rescan incoming channels and regenerate lighting tree.")
    grp.addKnob(btn_rebuild)
    
    grp.addKnob(nuke.Text_Knob('div_clear', '', 'Master Controls :'))
    
    btn_clear_solo = nuke.PyScript_Knob('clear_solos', 'Clear Solos', "import luma_forge\nluma_forge.clear_all_toggles('solo')")
    btn_clear_solo.setFlag(nuke.STARTLINE)
    grp.addKnob(btn_clear_solo)
    
    btn_clear_mute = nuke.PyScript_Knob('clear_mutes', 'Clear Mutes', "import luma_forge\nluma_forge.clear_all_toggles('mute')")
    btn_clear_mute.clearFlag(nuke.STARTLINE)
    grp.addKnob(btn_clear_mute)
    
    btn_clear_cc = nuke.PyScript_Knob('clear_disable_cc', 'Clear Disable CC', "import luma_forge\nluma_forge.clear_all_toggles('disable_cc')")
    btn_clear_cc.clearFlag(nuke.STARTLINE)
    grp.addKnob(btn_clear_cc)
    
    grp.addKnob(nuke.Text_Knob('div_foot', '', '<font color="#8a8a8a">LumaForge Dynamic Engine v1.0<br>'))
    
    # Hidden master state tracker for Solos
    knob_any_solo = nuke.Int_Knob('any_solo_active', 'any_solo_active')
    knob_any_solo.setValue(0)
    knob_any_solo.setFlag(nuke.INVISIBLE)
    grp.addKnob(knob_any_solo)
    
    # Configure callbacks
    grp['knobChanged'].setValue(KNOB_CHANGED_CALLBACK)
    
    # --- Internal Node Network Generation ---
    grp.begin()
    
    # Map sub-components by index to link them directly into master Multilights when available
    subcomp_map = {}
    sub_categories = ('Diffuse', 'Spec', 'SSS', 'Transmission')
    
    x_offset = -400
    y_offset = 150
    processed_layers = 0
    
    # 1. First Pass: Build component branches (Diffuse, Spec, SSS, Transmission)
    for cat in sub_categories:
        if not layers_dict.get(cat):
            continue
            
        grp.end()
        tab_knob = nuke.Tab_Knob(f"tab_{cat}", cat)
        grp.addKnob(tab_knob)
        grp.begin()
        
        for layer in layers_dict[cat]:
            if task:
                if task.isCancelled():
                    nuke.message("LumaForge build cancelled by user.")
                    grp.end()
                    del task
                    return
                task.setMessage(f"Building {cat} branch: {layer}...")
                processed_layers += 1
                task.setProgress(int((processed_layers / float(total_layers)) * 75) + 5)
                
            idx = get_subcomponent_index(layer)
            if idx not in subcomp_map:
                subcomp_map[idx] = []
                
            out_node = build_layer_branch(grp, in_node, layer, x_offset, y_offset)
            subcomp_map[idx].append((layer, out_node))
            x_offset += 180
            
    # 2. Second Pass: Build master Multilights and Core AOVs
    primary_branches = []
    primary_categories = ('Multilights', 'Core AOVs')
    
    for cat in primary_categories:
        if not layers_dict.get(cat):
            continue
            
        grp.end()
        tab_knob = nuke.Tab_Knob(f"tab_{cat}", cat)
        grp.addKnob(tab_knob)
        grp.begin()
        
        for layer in layers_dict[cat]:
            if task:
                if task.isCancelled():
                    nuke.message("LumaForge build cancelled by user.")
                    grp.end()
                    del task
                    return
                task.setMessage(f"Building {cat}: {layer}...")
                processed_layers += 1
                task.setProgress(int((processed_layers / float(total_layers)) * 75) + 5)
                
            idx = get_subcomponent_index(layer)
            
            # If this is a Multilight that has active sub-components (diffuse, spec, etc.), sum them first
            if cat == 'Multilights' and idx in subcomp_map:
                sub_list = subcomp_map[idx]
                curr_sub = sub_list[0][1]
                for j in range(1, len(sub_list)):
                    plus_sub = nuke.createNode('Merge2', 'operation plus name Plus_Sub_{}'.format(f"{layer}_{j}"), inpanel=False)
                    plus_sub.setInput(0, curr_sub)
                    plus_sub.setInput(1, sub_list[j][1])
                    plus_sub.setXYpos(x_offset, y_offset - 80)
                    curr_sub = plus_sub
                branch_input = curr_sub
                use_shuffle_in = False
            else:
                branch_input = in_node
                use_shuffle_in = True
                
            out_node, un_graded_node = build_layer_branch(grp, branch_input, layer, x_offset, y_offset, use_shuffle=use_shuffle_in, return_ungraded=True)
            primary_branches.append((layer, out_node, un_graded_node))
            x_offset += 220
            
    # 3. Recombination & Energy Conservation (Leftovers)
    if task:
        task.setMessage("Assembling additive RGB beauty and leftovers...")
        task.setProgress(85)
        
    x_base = 200
    y_base = 500
    
    # Calculate Leftovers = Input_RGB - sum(un_graded_primary_branches)
    leftover_dot = nuke.createNode('Dot', f'name Dot_Leftover_Start', inpanel=False)
    leftover_dot.setInput(0, in_node)
    leftover_dot.setXYpos(x_base + 34, y_base)
    
    curr_left = leftover_dot
    for layer_name, _, un_graded in primary_branches:
        min_node = nuke.createNode('Merge2', f'operation from name Minus_{layer_name}', inpanel=False)
        min_node.setInput(0, curr_left)
        min_node.setInput(1, un_graded)
        min_node.setXYpos(x_base, y_base + 40)
        curr_left = min_node
        y_base += 50
        
    # Mute Leftovers when ANY Solo is active so residual light doesn't leak into soloed views
    mult_leftover = nuke.createNode('Multiply', 'channels rgb name Mute_Leftovers_During_Solo', inpanel=False)
    mult_leftover['value'].setExpression('parent.any_solo_active == 1 ? 0 : 1')
    mult_leftover.setInput(0, curr_left)
    mult_leftover.setXYpos(x_base, y_base + 40)
    
    # Additive Reconstruction: Final_RGB = sum(graded_branches) + Leftovers
    if task:
        task.setMessage("Finalizing RGB output tree...")
        task.setProgress(92)
        
    y_base += 80
    curr_beauty = mult_leftover
    for layer_name, graded_out, _ in primary_branches:
        plus_node = nuke.createNode('Merge2', f'operation plus name Plus_{layer_name}', inpanel=False)
        plus_node.setInput(0, curr_beauty)
        plus_node.setInput(1, graded_out)
        plus_node.setXYpos(x_base, y_base)
        curr_beauty = plus_node
        y_base += 60
        
    # Strictly RGB Output ONLY - remove auxiliary channel bloat for optimal downstream performance
    rm_aux = nuke.createNode('Remove', 'operation keep channels rgb name Keep_Strict_RGB', inpanel=False)
    rm_aux.setInput(0, curr_beauty)
    rm_aux.setXYpos(x_base, y_base + 40)
    
    output_node.setInput(0, rm_aux)
    output_node.setXYpos(x_base, y_base + 120)
    
    grp.end()
    
    if task:
        task.setProgress(100)
        del task
        
    # Force UI refresh and channel header evaluation
    try:
        grp.channels()
        grp.bbox()
    except:
        pass


def build_layer_branch(group_node, branch_in, layer_name, x, y, use_shuffle=True, return_ungraded=False):
    """
    Constructs an individual lightweight grading chain inside the Group node
    and attaches corresponding UI knobs with inline checkboxes to the Group UI.
    """
    # 1. Create Internal Nodes
    if use_shuffle:
        shuff = nuke.createNode('Shuffle', f'name Shuffle_{layer_name} label {layer_name}', inpanel=False)
        try:
            shuff['in'].setValue(layer_name)
            shuff['in2'].setValue('rgba')
            shuff['out'].setValue('rgb')
            shuff['out2'].setValue('alpha')
        except:
            pass
        shuff.setInput(0, branch_in)
        shuff.setXYpos(x, y)
        last_node = shuff
    else:
        last_node = branch_in
        
    unpremt_out = last_node
    
    # Targeted Unpremult on RGB only
    unprem = nuke.createNode('Unpremult', f'channels rgb name Unprem_{layer_name}', inpanel=False)
    unprem.setInput(0, last_node)
    unprem.setXYpos(x, y + 50)
    
    exp = nuke.createNode('EXPTool', f'name Exp_{layer_name} mode 0', inpanel=False)
    exp.setInput(0, unprem)
    exp.setXYpos(x, y + 100)
    
    grd = nuke.createNode('Grade', f'name Grd_{layer_name} black_clamp false', inpanel=False)
    grd.setInput(0, exp)
    grd.setXYpos(x, y + 150)
    
    sat = nuke.createNode('Saturation', f'name Sat_{layer_name}', inpanel=False)
    sat.setInput(0, grd)
    sat.setXYpos(x, y + 200)
    
    prem = nuke.createNode('Premult', f'channels rgb name Prem_{layer_name}', inpanel=False)
    prem.setInput(0, sat)
    prem.setXYpos(x, y + 250)
    
    mult_solo = nuke.createNode('Multiply', f'channels rgb name MuteSolo_{layer_name}', inpanel=False)
    mult_solo.setInput(0, prem)
    mult_solo.setXYpos(x, y + 300)
    
    # 2. Attach UI Controls to Group Node
    group_node.end()
    
    grp_head = nuke.Tab_Knob(f"grp_{layer_name}", f"{layer_name} grade", nuke.TABBEGINGROUP)
    grp_head.setValue(True)
    group_node.addKnob(grp_head)
    
    group_node.addKnob(create_link_knob(f"{layer_name}_exposure", "Exposure", exp, "red"))
    group_node.addKnob(create_link_knob(f"{layer_name}_gain", "gain", grd, "white"))
    group_node.addKnob(create_link_knob(f"{layer_name}_multiply", "multiply", grd, "multiply"))
    group_node.addKnob(create_link_knob(f"{layer_name}_offset", "offset", grd, "add"))
    group_node.addKnob(create_link_knob(f"{layer_name}_gamma", "gamma", grd, "gamma"))
    group_node.addKnob(create_link_knob(f"{layer_name}_saturation", "saturation", sat, "saturation"))
    
    grp_foot = nuke.Tab_Knob(f"grp_end_{layer_name}", "", nuke.TABENDGROUP)
    group_node.addKnob(grp_foot)
    
    # Inline Checkbox Trio on single horizontal line
    chk_dis = nuke.Boolean_Knob(f"{layer_name}_disable_cc", "disable cc")
    chk_dis.setFlag(nuke.STARTLINE)
    chk_dis.setTooltip("Tick to disable the above grading changes for this component.")
    group_node.addKnob(chk_dis)
    
    chk_solo = nuke.Boolean_Knob(f"{layer_name}_solo", "solo")
    chk_solo.clearFlag(nuke.STARTLINE)
    chk_solo.setTooltip("Tick to view ONLY this component (and any other soloed components).")
    group_node.addKnob(chk_solo)
    
    chk_mute = nuke.Boolean_Knob(f"{layer_name}_mute", "mute")
    chk_mute.clearFlag(nuke.STARTLINE)
    chk_mute.setTooltip("Tick to mute (multiply by 0) this component's contribution.")
    group_node.addKnob(chk_mute)
    
    group_node.addKnob(nuke.Text_Knob(f"spacer_{layer_name}", "", ""))
    
    group_node.begin()
    
    # 3. Connect Expressions
    disable_expr = f"parent.{layer_name}_disable_cc == 1"
    exp['disable'].setExpression(disable_expr)
    grd['disable'].setExpression(disable_expr)
    sat['disable'].setExpression(disable_expr)
    
    # Mute and Multi-Light Solo logic expression
    solo_mute_expr = f"(parent.{layer_name}_mute == 1) ? 0 : ((parent.any_solo_active == 1) ? (parent.{layer_name}_solo == 1 ? 1 : 0) : 1)"
    mult_solo['value'].setExpression(solo_mute_expr)
    
    if return_ungraded:
        return mult_solo, unpremt_out
    return mult_solo
