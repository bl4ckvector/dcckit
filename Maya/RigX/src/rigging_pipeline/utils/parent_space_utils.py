"""
Parent Space Utilities
Handles dynamic parent space switching, constraint setup, and group creation.
"""

import maya.cmds as mc


class ParentSpaceSetup(object):
    """
    Centralized utilities for parent space setup, constraints, and group creation.
    """
    
    class SetParentRig(object):
        """
        Creates a dynamic parent system in Maya with options for any number of parents,
        their enum names, control, and object.
        """
        
        def __init__(self, control, obj, parents, enum_names, constraint_type="parent", attr_name="parentTo", constraint_mode="both"):
            super(ParentSpaceSetup.SetParentRig, self).__init__()

            self.control = control
            self.obj = obj
            self.parents = parents
            self.enum_names = enum_names
            self.constraint_type = constraint_type
            self.attr_name = attr_name
            self.constraint_mode = constraint_mode
            self.create_dynamic_parent()

        def create_dynamic_parent(self):
            # Ensure the control, object, and parents exist
            if not mc.objExists(self.control):
                mc.error(f"Control '{self.control}' does not exist.")
            
            if not mc.objExists(self.obj):
                mc.error(f"Object '{self.obj}' does not exist.")
            
            for parent in self.parents:
                if not mc.objExists(parent):
                    mc.error(f"Parent object '{parent}' does not exist.")

            # Create the constraint for the provided parents based on the constraint type
            nul = mc.listRelatives(self.control, p=True, c=False)[0]
            
            # Unlock target attributes before applying constraints
            attrs_to_unlock = []
            if self.constraint_mode in ["translate", "both"]:
                attrs_to_unlock.extend([f"{nul}.translateX", f"{nul}.translateY", f"{nul}.translateZ"])
            if self.constraint_mode in ["rotate", "both"]:
                attrs_to_unlock.extend([f"{nul}.rotateX", f"{nul}.rotateY", f"{nul}.rotateZ"])
            
            for attr in attrs_to_unlock:
                if mc.objExists(attr):
                    mc.setAttr(attr, lock=False)
            
            # Constraint type selection
            if self.constraint_type == "point":
                pCon = mc.pointConstraint(self.parents, nul, mo=True)[0]
            elif self.constraint_type == "orient":
                pCon = mc.orientConstraint(self.parents, nul, mo=True)[0]
            else:
                # For parent constraint, apply based on the constraint mode
                if self.constraint_mode == "translate":
                    pCon = mc.parentConstraint(self.parents, nul, mo=True, sr=["x", "y", "z"])[0]
                elif self.constraint_mode == "rotate":
                    pCon = mc.parentConstraint(self.parents, nul, mo=True, st=["x", "y", "z"])[0]
                else:
                    # Apply parent constraint on both translation and rotation
                    pCon = mc.parentConstraint(self.parents, nul, mo=True)[0]

            # Add the dynamic enum attribute on the control with the specified attr_name
            if mc.attributeQuery(self.attr_name, node=self.control, exists=True):
                mc.deleteAttr(self.control + "." + self.attr_name)
            
            mc.addAttr(self.control, ln=self.attr_name, at="enum", en=":".join(self.enum_names) + ":", k=True)

            # Get the constraint weight attributes and target names
            if self.constraint_type == "point":
                cAtr = mc.pointConstraint(pCon, q=True, wal=True)
                tgts = mc.pointConstraint(pCon, q=True, tl=True)
            elif self.constraint_type == "orient":
                cAtr = mc.orientConstraint(pCon, q=True, wal=True)
                tgts = mc.orientConstraint(pCon, q=True, tl=True)
            else:
                cAtr = mc.parentConstraint(pCon, q=True, wal=True)
                tgts = mc.parentConstraint(pCon, q=True, tl=True)

            # Create condition nodes for each target parent
            for i, tgt in enumerate(tgts):
                con = mc.createNode('condition', n=f'{self.control}_Par{tgt}')
                mc.setAttr(f"{con}.secondTerm", i)
                mc.setAttr(f"{con}.colorIfTrue", 1, 1, 1)
                mc.setAttr(f"{con}.colorIfFalse", 0, 0, 0)
                mc.connectAttr(f'{self.control}.{self.attr_name}', f"{con}.firstTerm", f=True)
                mc.connectAttr(f'{con}.outColorR', f'{pCon}.{cAtr[i]}', f=True)

            # Select the control at the end
            mc.select(self.control)

    @staticmethod
    def headSpace_finalize(target_node="RootX_M"):
        """
        Single method to execute all character finalization steps:
        1. Create matched group
        2. Setup neck parent spaces (translation + rotation)
        3. Apply neck constraints and lock attributes
        
        Args:
            target_node: Target node for matched group creation
        """
        try:
            # Step 1: Create matched group
            if not mc.objExists(target_node):
                mc.error(f"Target node '{target_node}' not found.")
                return
            
            group_name = f"{target_node}_con"
            pos = mc.xform(target_node, query=True, worldSpace=True, translation=True)
            rot = mc.xform(target_node, query=True, worldSpace=True, rotation=True)
            new_group = mc.group(em=True, name=group_name)
            mc.xform(new_group, worldSpace=True, translation=pos)
            mc.xform(new_group, worldSpace=True, rotation=rot)
            mc.parent(new_group, target_node)
            print(f"✅ Successfully created {new_group} and parented it under {target_node}.")
            
            # Step 2: Setup parent spaces for neck control
            control_name = 'IKSplineNeck3_M'
            object_name = 'IKOffsetSplineNeck3_M'
            parent_names = ['RootX_M_con', 'IKSpine3X_M', 'IKSplineNeck1X_M', 'Main']
            enum_names = ['Root', 'Chest', 'neck', 'world']

            print("Setting up parent spaces for neck control...")
            # Translation space
            ParentSpaceSetup.SetParentRig(
                control_name, object_name, parent_names, enum_names,
                constraint_type='parent', attr_name='PointSpace', constraint_mode='translate'
            )
            # Rotation space
            ParentSpaceSetup.SetParentRig(
                control_name, object_name, parent_names, enum_names,
                constraint_type='parent', attr_name='OrientSpace', constraint_mode='rotate'
            )
            print(f"✅ Parent spaces setup complete for {control_name}")
            
            # Step 3: Apply constraints and lock attributes
            print("Applying constraints and attributes...")
            follow_attrs = ["followChest", "followMain", "followRoot"]
            for attr in follow_attrs:
                if mc.attributeQuery(attr, node=control_name, exists=True):
                    mc.setAttr(f"{control_name}.{attr}", 0, l=1, k=0, cb=0)
            print(f"✅ Locked follow attributes on {control_name}")

            main_extra = 'MainExtra2'
            offset_shape = 'IKOffsetSplineNeck3_M'
            if mc.objExists(main_extra) and mc.objExists(offset_shape):
                mc.scaleConstraint(main_extra, offset_shape)
                print(f"✅ Scale constraint applied: {main_extra} -> {offset_shape}")
            else:
                print(f"⚠️ Cannot apply scale constraint: {main_extra} or {offset_shape} not found")
            
        except Exception as e:
            print(f"⚠️ Error in Monster finalization: {e}")
            raise

    @staticmethod
    def print_results(obj_instance):
        """
        Print all available public methods of an object instance.
        Common utility for all character finalization scripts.
        
        Args:
            obj_instance: The object instance to print methods from
        """
        print(f"\n{'='*60}")
        print(f"Available Methods for {obj_instance.__class__.__name__}:")
        print(f"{'='*60}")
        methods = [method for method in dir(obj_instance) if not method.startswith('_') and callable(getattr(obj_instance, method))]
        for i, method in enumerate(methods, 1):
            print(f"  {i}. {method}()")
        print(f"{'='*60}\n")

    @staticmethod
    def execute_with_undo(chunk_name, execute_func):
        """
        Execute a function within a single undo chunk.
        One undo reverts all operations.
        
        Args:
            chunk_name: Name of the undo chunk
            execute_func: Function to execute
        """
        try:
            mc.undoInfo(openChunk=True, chunkName=chunk_name)
            execute_func()
            mc.undoInfo(closeChunk=True)
        except Exception as e:
            mc.undoInfo(closeChunk=True)
            print(f"\n{'='*60}")
            print(f"❌ {chunk_name} Failed!")
            print(f"Error: {e}")
            print(f"{'='*60}\n")
            raise
