'''
charZebuHuman Finalization Script

'''

import maya.cmds as mc

class charZebuHumanFinalize:
    
    def __init__(self,character_name='ZebuHuman'):
        self.character_name = character_name

    def run (self):
        print('I am batman')

def run():
    charZebuHumanFinalize("ZebuHuman").run()

if __name__ == "__main__":
    run()