import maya.cmds as cmds

class AttributeConnector:
    def __init__(self):
        self.window_name = "AttrConnectWindow"
        self.build_ui()

    def build_ui(self):
        # 1. Check if window exists and delete if true
        if cmds.window(self.window_name, exists=True):
            cmds.deleteUI(self.window_name)

        # 2. Create Window
        self.window = cmds.window(self.window_name, title="Connect Attribute", widthHeight=(400, 220))
        
        # Main Layout
        main_layout = cmds.columnLayout(adjustableColumn=True, rowSpacing=10, columnOffset=['both', 10])

        # --- Section 1: Driver Attribute ---
        cmds.text(label="1. Driver Attribute (Source)", align="left", font="boldLabelFont")
        self.driver_tf = cmds.textFieldButtonGrp(
            label='Driver:', 
            placeholderText='e.g., ctrl.translateY', 
            buttonLabel='Load Sel',
            columnWidth3=[80, 220, 60],
            buttonCommand=self.load_driver_attr
        )

        # --- Section 2: Driven Objects ---
        cmds.text(label="2. Driven Objects (Targets)", align="left", font="boldLabelFont")
        self.driven_tf = cmds.textFieldButtonGrp(
            label='Objects:', 
            placeholderText='pCube1 pSphere1...', 
            buttonLabel='Load Sel',
            columnWidth3=[80, 220, 60],
            buttonCommand=self.load_driven_objects
        )

        # --- Section 3: Attribute Name ---
        cmds.separator(height=5, style='none')
        cmds.text(label="3. Attribute Settings", align="left", font="boldLabelFont")
        
        # New Field for Attribute Name
        self.attr_name_tf = cmds.textFieldGrp(
            label='Attr Name:',
            text='Cscale',  # Default value
            placeholderText='Name of attr to create',
            columnWidth2=[80, 280]
        )

        cmds.separator(height=10, style='in')

        # --- Connect Button ---
        cmds.button(label="Create & Connect", height=40, backgroundColor=[0.3, 0.5, 0.6], command=self.run_connection)

        cmds.showWindow(self.window)

    # --- Helper: Load selected object.attribute ---
    def load_driver_attr(self, *args):
        selection = cmds.ls(selection=True)
        if selection:
            channel_box = 'mainChannelBox'
            selected_attrs = cmds.channelBox(channel_box, query=True, selectedMainAttributes=True)
            
            if selected_attrs:
                full_name = "{}.{}".format(selection[0], selected_attrs[0])
                cmds.textFieldButtonGrp(self.driver_tf, edit=True, text=full_name)
            else:
                cmds.textFieldButtonGrp(self.driver_tf, edit=True, text=selection[0] + ".")
        else:
            cmds.warning("Please select an object.")

    # --- Helper: Load selected objects ---
    def load_driven_objects(self, *args):
        selection = cmds.ls(selection=True)
        if selection:
            obj_str = " ".join(selection)
            cmds.textFieldButtonGrp(self.driven_tf, edit=True, text=obj_str)

    # --- MAIN LOGIC ---
    def run_connection(self, *args):
        # 1. Get data from UI
        driver_full = cmds.textFieldButtonGrp(self.driver_tf, query=True, text=True)
        driven_raw = cmds.textFieldButtonGrp(self.driven_tf, query=True, text=True)
        target_attr_name = cmds.textFieldGrp(self.attr_name_tf, query=True, text=True) 

        # 2. Parse the objects list safely
        driven_list = driven_raw.split()

        # Basic Validation
        if not driver_full or not driven_list:
            cmds.warning("Please ensure Driver and Objects fields are filled.")
            return
        
        if not target_attr_name:
            cmds.warning("Please enter an Attribute Name.")
            return

        # 3. Iterate through objects
        success_count = 0
        
        for obj in driven_list:
            if not cmds.objExists(obj):
                print("Skipping {}: Object does not exist.".format(obj))
                continue

            # A. Get the Shape Node
            shapes = cmds.listRelatives(obj, shapes=True, fullPath=True)
            
            if not shapes:
                print("Skipping {}: No shape node found.".format(obj))
                continue
            
            shape_node = shapes[0]

            # B. Check/Create the CUSTOM attribute on the Shape
            if not cmds.attributeQuery(target_attr_name, node=shape_node, exists=True):
                cmds.addAttr(shape_node, longName=target_attr_name, attributeType='float', keyable=True)
                print("Created '{}' on {}".format(target_attr_name, shape_node))
            
            # C. Connect Driver -> Shape.CustomAttr
            try:
                # Use .format for older python compatibility
                destination = "{}.{}".format(shape_node, target_attr_name)
                cmds.connectAttr(driver_full, destination, force=True)
                success_count += 1
            except Exception as e:
                cmds.warning("Could not connect to {}: {}".format(shape_node, e))

        print("--- Complete: Connected {} shapes using attribute '{}'. ---".format(success_count, target_attr_name))

# Run the tool
AttributeConnector()