//
// Copyright (C) 2023  Autodesk, Inc. All Rights Reserved. 
// 
// SPDX-License-Identifier: Apache-2.0 
//
use glyph;
use gl;
use glu;
use gltext;
use rvtypes;
use commands;
use app_utils;

documentation: """
This is an rvio overlay script. Overlay scripts are Mu modules which
contain a function called main() with specific arguments which rvio
will supply. This script is not used by rv.

Draws the frame number on lower-right part the image. You specify
the opacity, greyscale value, and point size of the font as args. 

----
  rvio in.#.jpg -o out.mov -overlay frameburn .4 1.0 30.0
----

The above example will render a frame number in the bottom right
corner of the image with an opacity of 0.4 a greyscale value of 1
(white) and point size 30.0.

To change the font you must hack the frameburn.mu file to call
gltext.init() prior to setting the font size. The argument to
gltext.init() should be a path to a .ttf file. On the mac you need to
make sure this file is not "old" style -- 
it needs to have all of the font data in the data fork of the file.
""";

module: burnin
{
    documentation: "See module documentation.";

    \: main (void; int w, int h, 
             int tx, int ty,
             int tw, int th,
             bool stereo,
             bool rightEye,
             int frame,
             [string] argv)
    {
        setupProjection(w, h);
        glEnable(GL_BLEND);
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);

        let _ : topLeft : topCenter : topRight : bottomLeft : bottomCenter : bottomRight :  _  = argv;




        if (topLeft != "")
        {
            let infovals = topLeft.split(",");
            let spacing = 0;
            let sizing = 25;

            for_each (text; infovals)
            {
                gltext.size(int(sizing));
                let value = string(text);

                let b      = gltext.bounds(value),
                    sh     = b[1] + b[3],
                    sw     = b[0] + b[2],
                    margin = sizing,
                    x      = margin,
                    y      = h - sh - margin,
                    g      = float(1),
                    c      = Color(g, g, g, float(1));
                    
                print("HEY: Writing %s in x: %s\n" % (text, x));
                glColor(c);
                gltext.color(c);
                gltext.writeAt(x, y + spacing, value);
                spacing -= sizing;
            }
            
        }


        if (topCenter != "")
        {
            let infovals = topCenter.split(",");
            let spacing = 0;
            let sizing = 25;

            for_each (text; infovals)
            {
                gltext.size(int(sizing));
                let value = string(text);

                let b      = gltext.bounds(value),
                    sh     = b[1] + b[3],
                    sw     = b[0] + b[2],
                    margin = sizing,
                    x      = (w - sw)/2, 
                    y      = h - sh - margin,
                    g      = float(1),
                    c      = Color(g, g, g, float(1));
                    
                print("HEY: Writing %s in x: %s\n" % (text, x));
                glColor(c);
                gltext.color(c);
                gltext.writeAt(x, y + spacing, value);
                spacing -= sizing;
            }
            
        }






        if (topRight != "")
        {
            let infovals = topRight.split(",");
            let spacing = 0;
            let sizing = 25;

            for_each (text; infovals)
            {
                gltext.size(int(sizing));
                let value = string(text);

                let b      = gltext.bounds(value),
                    sh     = b[1] + b[3],
                    sw     = b[0] + b[2],
                    margin = sizing,
                    x      = w - sw - margin,
                    y      = h - sh - margin,
                    g      = float(1),
                    c      = Color(g, g, g, float(1));
                    
                glColor(c);
                gltext.color(c);
                gltext.writeAt(x, y + spacing, value);
                spacing -= sizing;
            }
            
        }



        if (bottomLeft != "")
        {
            let infovals = reverse(bottomLeft.split(","));
            let spacing = 0;
            let sizing = 25;

            for_each (text; infovals)
            {
                gltext.size(int(sizing));
                let value = string(text);

                let b      = gltext.bounds(value),
                    sh     = b[1] + b[3],
                    sw     = b[0] + b[2],
                    margin = sizing,
                    x      = margin,
                    y      = margin,
                    g      = float(1),
                    c      = Color(g, g, g, float(1));
                    
                print("HEY: Writing %s in x: %s\n" % (text, x));
                glColor(c);
                gltext.color(c);
                gltext.writeAt(x, y + spacing, value);
                spacing += sizing;
            }
            
        }


        if (bottomCenter != "")
        {
            let infovals = reverse(bottomCenter.split(","));
            let spacing = 0;
            let sizing = 25;

            for_each (text; infovals)
            {
                gltext.size(int(sizing));
                let value = string(text);

                let b      = gltext.bounds(value),
                    sh     = b[1] + b[3],
                    sw     = b[0] + b[2],
                    margin = sizing,
                    x      = (w - sw)/2, 
                    y      = margin,
                    g      = float(1),
                    c      = Color(g, g, g, float(1));
                    
                print("HEY: Writing %s in x: %s\n" % (text, x));
                glColor(c);
                gltext.color(c);
                gltext.writeAt(x, y + spacing, value);
                spacing += sizing;
            }
            
        }


        if(bottomRight != "")
        {
            let infovals = reverse(bottomRight.split(","));
            let spacing = 0;
            let sizing = 25;

            for_each (text; infovals)
            {
                gltext.size(int(sizing));
                let value = string(text);

                let b      = gltext.bounds(value),
                    sh     = b[1] + b[3],
                    sw     = b[0] + b[2],
                    margin = sizing,
                    x      = w - sw - margin,
                    y      = margin,
                    g      = float(1),
                    c      = Color(g, g, g, float(1));
                    
                glColor(c);
                gltext.color(c);
                gltext.writeAt(x, y + spacing, value);
                spacing += sizing;
        }
        }

    }
}
