"""
ControlMapping Validation Module
Validates that required controls exist and have correct controlMapping values
"""

import maya.cmds as cmds

DESCRIPTION = "Validate that global_CTRL, main_CTRL, and root_CTRL exist and have correct controlMapping values"

# Expected controls and their mapping values
REQUIRED_CONTROLS = {
    "global_CTRL": "1",
    "main_CTRL": "2",
    "root_CTRL": "3"
}


def run_validation(mode="check", objList=None):
    """Run the control mapping validation"""
    issues = []
    
    try:
        # Check each required control
        for ctrl_name, expected_mapping in REQUIRED_CONTROLS.items():
            # Check if control exists
            if not cmds.objExists(ctrl_name):
                issues.append({
                    'object': ctrl_name,
                    'message': f"Missing required control: '{ctrl_name}'",
                    'fixed': False
                })
                continue
            
            # Use shared control mapping functions
            from rigging_pipeline.utils.rig_utils.utils_control_mapping import (
                add_control_mapping_attribute,
                get_control_mapping_value
            )
            
            # Check if controlMapping attribute exists
            current_mapping = get_control_mapping_value(ctrl_name)
            
            if current_mapping is None:
                if mode == "fix":
                    # Try to add the controlMapping attribute
                    if add_control_mapping_attribute(ctrl_name, expected_mapping):
                        issues.append({
                            'object': ctrl_name,
                            'message': f"Added controlMapping attribute with value '{expected_mapping}' to '{ctrl_name}'",
                            'fixed': True
                        })
                    else:
                        issues.append({
                            'object': ctrl_name,
                            'message': f"Failed to add controlMapping to '{ctrl_name}'",
                            'fixed': False
                        })
                else:
                    issues.append({
                        'object': ctrl_name,
                        'message': f"{ctrl_name}: control mapping not set",
                        'fixed': False
                    })
                continue
            
            # Check if the mapping value matches expected
            if current_mapping != expected_mapping:
                if mode == "fix":
                    # Try to fix the mapping value
                    if add_control_mapping_attribute(ctrl_name, expected_mapping):
                        issues.append({
                            'object': ctrl_name,
                            'message': f"Updated controlMapping from '{current_mapping}' to '{expected_mapping}' for '{ctrl_name}'",
                            'fixed': True
                        })
                    else:
                        issues.append({
                            'object': ctrl_name,
                            'message': f"Failed to update controlMapping for '{ctrl_name}'",
                            'fixed': False
                        })
                else:
                    issues.append({
                        'object': ctrl_name,
                        'message': f"Control '{ctrl_name}' has incorrect controlMapping value: '{current_mapping}' (expected: '{expected_mapping}')",
                        'fixed': False
                    })
            else:
                # Mapping is correct
                issues.append({
                    'object': ctrl_name,
                    'message': f"Control '{ctrl_name}' has correct controlMapping value: '{expected_mapping}'",
                    'fixed': True
                })
        
        # Determine status
        total_checked = len(REQUIRED_CONTROLS)
        total_issues = len([i for i in issues if not i.get('fixed', False)])
        
        if total_issues == 0:
            status = "success"
        else:
            status = "warning" if mode == "check" else "success"
        
        return {
            "status": status,
            "issues": issues,
            "total_checked": total_checked,
            "total_issues": total_issues
        }
        
    except Exception as e:
        return {
            "status": "error",
            "issues": [{
                'object': "Scene",
                'message': f"Error during control mapping validation: {str(e)}",
                'fixed': False
            }],
            "total_checked": 0,
            "total_issues": 1
        }
