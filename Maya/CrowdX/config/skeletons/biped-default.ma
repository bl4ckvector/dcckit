//Maya ASCII 2024 scene
//Name: creature_04.ma
//Last modified: Thu, Jun 18, 2026 03:08:36 PM
//Codeset: 1252
requires maya "2024";
requires "mtoa" "5.3.4.1";
requires "stereoCamera" "10.0";
currentUnit -l centimeter -a degree -t film;
fileInfo "application" "maya";
fileInfo "product" "Maya 2024";
fileInfo "version" "2024";
fileInfo "cutIdentifier" "202310181224-69282f2959";
fileInfo "osv" "Windows 11 Pro v2009 (Build: 26100)";
fileInfo "UUID" "68A15FAB-4BE9-9AA9-0621-9A82E0D0DF83";
createNode joint -n "Hips";
	rename -uid "30A35ACD-4CB3-D555-DD61-5C9CE1CE97CB";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" 3.0949369829613715e-05 9.9927310943603516 -0.1254638135433197 ;
	setAttr ".r" -type "double3" -3.1780125345961146e-30 -1.9083328088781101e-14 1.9083328088781101e-14 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "Spine" -p "Hips";
	rename -uid "FCE30D53-4A7C-4AC1-DB4E-3EBDC945C68F";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" -6.1620085034519434e-08 1.6494932174682617 0.21037304401397705 ;
	setAttr ".r" -type "double3" -5.252394402783561e-14 -4.1176210594765844e-07 5.1019869657781739e-06 ;
	setAttr ".s" -type "double3" 0.99999999999999989 0.99999999999999967 1 ;
	setAttr ".jo" -type "double3" -5.8142888985342838 0 0 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "Spine1" -p "Spine";
	rename -uid "C756C801-4311-BB2C-FC3F-C0A82310D125";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" 1.2006093186300859e-07 1.1106017827987671 0.038594454526901245 ;
	setAttr ".r" -type "double3" -2.4704668586621421e-14 -1.7217947971154125e-06 -4.9234245399814094e-08 ;
	setAttr ".s" -type "double3" 0.99999999999999978 0.99999999999999956 1.0000000000000002 ;
	setAttr ".jo" -type "double3" -4.5928713556777154e-06 0 0 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "Spine2" -p "Spine1";
	rename -uid "3CE14B0B-424D-E3AD-5893-8D9D7032F5C8";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" 1.400605498247387e-07 1.2752653360366821 -0.14625750482082367 ;
	setAttr ".r" -type "double3" 4.4255958422977455e-14 4.0039676114756239e-06 1.1755575991371607e-06 ;
	setAttr ".s" -type "double3" 1 0.99999999999999956 1.0000000000000002 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "Neck" -p "Spine2";
	rename -uid "34171784-4D4C-FECF-1A4E-3E9342C3F4C8";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" 1.0821361229318427e-06 1.9439511299133301 0.050816651433706284 ;
	setAttr ".r" -type "double3" 89.999918144357494 -11.856976172698776 90.000011661861407 ;
	setAttr ".s" -type "double3" 1 0.99999999999999978 1.0000000000000002 ;
	setAttr ".jo" -type "double3" 5.814293491405639 0 0 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "Head" -p "Neck";
	rename -uid "888A34C9-4508-07B6-FE91-F3A903081C71";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" 1.2581913471221924 0.20714244246482849 4.6348441173904575e-06 ;
	setAttr ".r" -type "double3" 0.00021361859226288639 -0.00033280127132250578 0.023193194368251117 ;
	setAttr ".s" -type "double3" 0.99999999999999911 0.99999999999999978 0.99999999999999956 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "HeadTop_End" -p "Head";
	rename -uid "0537B446-4903-82ED-9BD7-E29E43B8410C";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" 0.53338152170181274 0.087847359478473663 -3.6955971154384315e-06 ;
	setAttr ".r" -type "double3" 2.1870755211612704e-05 -8.8331773857417754e-05 3.1443416894117084e-15 ;
	setAttr ".s" -type "double3" 1 1.0000000000000002 1.0000000000000004 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "LeftShoulder" -p "Spine2";
	rename -uid "AF55521C-4483-97E8-415D-77B874E1DDFB";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" 0.20594032108783722 1.3281382322311401 -0.29605233669281006 ;
	setAttr ".r" -type "double3" -4.1159733788228134 -18.78766590036777 -88.918680154306188 ;
	setAttr ".s" -type "double3" 0.99999999999999989 1.0000000000000002 0.99999999999999989 ;
	setAttr ".jo" -type "double3" -76.384563943903515 88.571894400583361 179.94786067963952 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "LeftArm" -p "LeftShoulder";
	rename -uid "3C0CEF88-467E-FF3A-91AA-E5AD8651F234";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" -2.27077317237854 0.029070260003209114 0.40668240189552307 ;
	setAttr ".r" -type "double3" 12.373896014974152 13.968064144268704 4.4098067866697601 ;
	setAttr ".s" -type "double3" 1.0000000000000007 1 1.0000000000000002 ;
	setAttr ".jo" -type "double3" -11.431373735460282 0 -1.3766300464721837 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "LeftForeArm" -p "LeftArm";
	rename -uid "1FA36355-4023-FB16-1784-5DBC58809041";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" -1.4356434345245361 0.12549102306365967 2.5710489749908447 ;
	setAttr ".r" -type "double3" 4.6979392665488273 -0.33383959290311255 4.0557635317528398 ;
	setAttr ".s" -type "double3" 0.99999999999999989 0.99999999999999967 0.99999999999999989 ;
	setAttr ".jo" -type "double3" -4.7097574647494236 0 5.8466732691235856 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "LeftHand" -p "LeftForeArm";
	rename -uid "FB413712-4298-0EA5-0F9E-51B008B55716";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" -1.0157101154327393 -0.49395245313644409 2.3410258293151855 ;
	setAttr ".r" -type "double3" -36.074271390870088 80.941298797307823 -34.390480126770612 ;
	setAttr ".s" -type "double3" 1.0000000000000002 0.99999999999999989 0.99999999999999944 ;
	setAttr ".jo" -type "double3" 7.6869639222747805 11.174619752817504 0.90615369986274141 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "LeftHandThumb1" -p "LeftHand";
	rename -uid "B85FA8A5-4F9B-22FF-B9DD-62AF11CE7E39";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" -0.22283332049846649 -0.29608374834060669 0.15028949081897736 ;
	setAttr ".r" -type "double3" 6.3611093629270335e-15 -3.1805546814635176e-15 3.1805546814635168e-15 ;
	setAttr ".s" -type "double3" 1.0000000000000002 0.99999999999999978 0.99999999999999989 ;
	setAttr ".jo" -type "double3" -29.475497163413184 32.90009094049195 69.720393159077631 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "LeftHandThumb2" -p "LeftHandThumb1";
	rename -uid "503B2899-46A3-29A8-DFD8-D5A3D012ECEB";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" -0.42607894539833069 0.34904307126998901 -0.0039660497568547726 ;
	setAttr ".r" -type "double3" 2.5444437451708134e-14 6.3611093629270335e-15 1.4124500153760508e-30 ;
	setAttr ".s" -type "double3" 1.0000000000000002 1.0000000000000004 1.0000000000000004 ;
	setAttr ".jo" -type "double3" 5.6129509421862593 0 0 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "LeftHandThumb3" -p "LeftHandThumb2";
	rename -uid "9383F889-4DE4-7533-E98D-549EC10AB983";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" -0.22496055066585541 0.22644500434398651 0.081063106656074524 ;
	setAttr ".r" -type "double3" -1.2722218725854067e-14 1.5902773407317584e-14 -9.5416640443905519e-15 ;
	setAttr ".s" -type "double3" 1.0000000000000004 0.99999999999999978 1.0000000000000004 ;
	setAttr ".jo" -type "double3" -10.664470494689631 0 0 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "LeftHandThumb4" -p "LeftHandThumb3";
	rename -uid "105927F9-4D93-566C-94CC-019BA5CD9AA5";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" -0.1459227055311203 0.13461779057979584 0.078856475651264191 ;
	setAttr ".r" -type "double3" 6.3611093629270335e-15 -3.1805546814635168e-15 -3.1805546814635168e-15 ;
	setAttr ".s" -type "double3" 1 1 1.0000000000000002 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "LeftHandIndex1" -p "LeftHand";
	rename -uid "6C4165D5-41BD-BD7A-0F78-41B5EA71CE46";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" -1.0810698270797729 -0.32102480530738831 -0.10031557828187943 ;
	setAttr ".s" -type "double3" 1.0000000000000002 0.99999999999999989 1.0000000000000002 ;
	setAttr ".jo" -type "double3" -54.340004410035789 12.270865921100006 51.938231833832454 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "LeftHandIndex2" -p "LeftHandIndex1";
	rename -uid "7F0B8762-4832-2D3D-90E6-4DBD56B6FC65";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" -0.30975902080535889 0.25807991623878479 0.21856367588043213 ;
	setAttr ".r" -type "double3" -3.1805546814635168e-15 -1.2722218725854067e-14 -1.590277340731758e-15 ;
	setAttr ".s" -type "double3" 0.99999999999999978 0.99999999999999967 1.0000000000000002 ;
	setAttr ".jo" -type "double3" 8.1091683935449499 0 0 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "LeftHandIndex3" -p "LeftHandIndex2";
	rename -uid "59AD9C7A-4DD6-B2AB-CC5D-9281A418AA77";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" -0.21773424744606018 0.15749871730804443 0.11007937043905258 ;
	setAttr ".r" -type "double3" -3.1805546814635168e-15 3.1805546814635168e-15 -6.3611093629270335e-15 ;
	setAttr ".s" -type "double3" 1.0000000000000002 0.99999999999999967 1.0000000000000004 ;
	setAttr ".jo" -type "double3" 4.9429679827661319 0 0 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "LeftHandIndex4" -p "LeftHandIndex3";
	rename -uid "7CDDEA70-40DE-5B10-1234-AE934C2EA0B6";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" -0.14613457024097443 0.11167912930250168 0.064498014748096466 ;
	setAttr ".r" -type "double3" 7.9513867036587903e-15 -2.0673605429512861e-14 1.2722218725854067e-14 ;
	setAttr ".s" -type "double3" 0.99999999999999978 0.99999999999999944 0.99999999999999967 ;
	setAttr ".jo" -type "double3" -2.809836164639892e-06 0 0 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "LeftHandMiddle1" -p "LeftHand";
	rename -uid "C7F26F35-4A86-171D-4720-86AC3C90223C";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" -1.0784726142883301 -0.03499247133731842 -0.15036270022392273 ;
	setAttr ".r" -type "double3" 5.5659706925611543e-15 6.3611093629270335e-15 -6.3611093629270335e-15 ;
	setAttr ".s" -type "double3" 0.99999999999999989 0.99999999999999911 1 ;
	setAttr ".jo" -type "double3" -54.483941942644613 7.2186227024988172 48.338778796706819 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "LeftHandMiddle2" -p "LeftHandMiddle1";
	rename -uid "A59EACEB-4F66-3C88-9F64-0489A021BEA0";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" -0.33758926391601562 0.25706601142883301 0.33030194044113159 ;
	setAttr ".r" -type "double3" 1.5902773407317576e-15 -3.180554681463516e-15 9.5416640443905487e-15 ;
	setAttr ".s" -type "double3" 1.0000000000000002 0.99999999999999956 1.0000000000000004 ;
	setAttr ".jo" -type "double3" 9.8457880476547306 0 0 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "LeftHandMiddle3" -p "LeftHandMiddle2";
	rename -uid "850A63C7-4553-2720-54A6-1EAE09D50581";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" -0.2261490523815155 0.21898174285888672 0.18143653869628906 ;
	setAttr ".r" -type "double3" -1.5902773407317584e-15 3.180554681463516e-15 -6.361109362927032e-15 ;
	setAttr ".s" -type "double3" 0.99999999999999978 0.99999999999999944 1.0000000000000002 ;
	setAttr ".jo" -type "double3" -5.4925175059610813 0 0 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "LeftHandMiddle4" -p "LeftHandMiddle3";
	rename -uid "BA1752C5-4DA5-D622-5B1A-6C9FBE06F620";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" -0.13692259788513184 0.12145989388227463 0.12203731387853622 ;
	setAttr ".r" -type "double3" -1.5902773407317584e-15 -7.9513867036587919e-15 1.1034765745125397e-31 ;
	setAttr ".s" -type "double3" 1.0000000000000002 0.99999999999999989 1.0000000000000004 ;
	setAttr ".jo" -type "double3" 2.6908069061089322e-06 0 0 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "LeftHandPinky1" -p "LeftHand";
	rename -uid "2958CE90-40E5-3F04-25AE-8FA1DA8E3BB7";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" -0.88031905889511108 0.43556737899780273 0.07657284289598465 ;
	setAttr ".r" -type "double3" -4.6346016129526641e-31 -9.5416640443905487e-15 5.5659706925611528e-15 ;
	setAttr ".s" -type "double3" 1 0.99999999999999944 1 ;
	setAttr ".jo" -type "double3" -50.874716436475772 2.8896715398845734 45.335968845750308 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "LeftHandPinky2" -p "LeftHandPinky1";
	rename -uid "09BC2F83-4E8C-079C-6FCF-74BFD419D8AE";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" -0.14971116185188293 0.20856712758541107 0.18732871115207672 ;
	setAttr ".r" -type "double3" 6.3611093629270335e-15 -3.1805546814635168e-15 -3.1805546814635168e-15 ;
	setAttr ".s" -type "double3" 1.0000000000000002 0.99999999999999989 1.0000000000000002 ;
	setAttr ".jo" -type "double3" 10.914440054754728 0 0 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "LeftHandPinky3" -p "LeftHandPinky2";
	rename -uid "32EE4E10-498C-CCBB-5AE6-7895EAE1273C";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" -0.11144539713859558 0.13770982623100281 0.17287813127040863 ;
	setAttr ".r" -type "double3" -6.3611093629270351e-15 -6.3611093629270351e-15 6.3611093629270351e-15 ;
	setAttr ".s" -type "double3" 1.0000000000000004 0.99999999999999978 1.0000000000000002 ;
	setAttr ".jo" -type "double3" -1.2527693619647733 0 0 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "LeftHandPinky4" -p "LeftHandPinky3";
	rename -uid "D96BC283-4B3C-BFA8-CE72-61A8F7B70A36";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" -0.084177464246749878 0.10113605111837387 0.13282249867916107 ;
	setAttr ".r" -type "double3" 3.180554681463516e-15 -9.5416640443905503e-15 9.5416640443905503e-15 ;
	setAttr ".s" -type "double3" 1 0.99999999999999933 0.99999999999999989 ;
	setAttr ".jo" -type "double3" 1.8554911230789515e-06 0 0 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "LeftHandRing1" -p "LeftHand";
	rename -uid "3BE158F7-45FE-E53F-8ED7-B9AD8B5062EB";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" -0.99388760328292847 0.22019097208976746 -0.059691149741411209 ;
	setAttr ".s" -type "double3" 0.99999999999999989 0.99999999999999944 1 ;
	setAttr ".jo" -type "double3" -47.75577353241119 4.7328621188668665 46.608564455680238 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "LeftHandRing2" -p "LeftHandRing1";
	rename -uid "027299F3-46A1-CE51-E667-3FBC2D97F5C8";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" -0.25749805569648743 0.27005049586296082 0.25362804532051086 ;
	setAttr ".r" -type "double3" -6.3611093629270335e-15 -3.1805546814635176e-15 -1.113194138512231e-14 ;
	setAttr ".s" -type "double3" 1.0000000000000007 1.0000000000000004 1.0000000000000004 ;
	setAttr ".jo" -type "double3" 3.6483608591862309 0 0 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "LeftHandRing3" -p "LeftHandRing2";
	rename -uid "EB75F229-41AE-EE38-1CA8-E0A84F87E5BE";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" -0.22397151589393616 0.19677084684371948 0.2334049791097641 ;
	setAttr ".r" -type "double3" 0 3.1805546814635168e-15 0 ;
	setAttr ".s" -type "double3" 1.0000000000000004 0.99999999999999922 1 ;
	setAttr ".jo" -type "double3" -7.4877199512358761 0 0 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "LeftHandRing4" -p "LeftHandRing3";
	rename -uid "983C2226-4AAC-CC55-0A14-5D83B0701A76";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" -0.12039875984191895 0.088524706661701202 0.13818445801734924 ;
	setAttr ".r" -type "double3" -2.5444437451708134e-14 6.3611093629270327e-15 -3.1805546814635183e-15 ;
	setAttr ".s" -type "double3" 1.0000000000000004 0.99999999999999911 1.0000000000000004 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "RightShoulder" -p "Spine2";
	rename -uid "2D0F85B0-4921-73FC-3742-EFB4CA81BDAD";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" -0.20599833130836487 1.3281382322311401 -0.29605230689048767 ;
	setAttr ".r" -type "double3" -4.1159733788228268 -18.787665900367763 -88.918680154306159 ;
	setAttr ".s" -type "double3" 0.99999999999999989 1 1 ;
	setAttr ".jo" -type "double3" 103.61543592868374 -88.571897890413226 -179.94787075624077 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "RightArm" -p "RightShoulder";
	rename -uid "7DAA7F23-4F85-5C2F-F968-4D9666FEA288";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" 2.2707736492156982 -0.029070101678371429 -0.40667957067489624 ;
	setAttr ".r" -type "double3" 12.373896014974136 13.968064144268183 4.4098067866696935 ;
	setAttr ".s" -type "double3" 1.0000000000000007 0.99999999999999967 1.0000000000000002 ;
	setAttr ".jo" -type "double3" -11.431373735460188 2.2765814055913074e-13 -1.3766300464722439 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "RightForeArm" -p "RightArm";
	rename -uid "74213AA3-426E-BF9D-F6AC-849E53A3DADB";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" 1.4356496334075928 -0.12549087405204773 -2.5710451602935791 ;
	setAttr ".r" -type "double3" 4.6979392665488717 -0.33383959290325693 4.0557635317528185 ;
	setAttr ".s" -type "double3" 0.99999999999999967 0.99999999999999989 0.99999999999999889 ;
	setAttr ".jo" -type "double3" -4.7097574647492264 2.5186017383839224e-13 5.8466732691235341 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "RightHand" -p "RightForeArm";
	rename -uid "DF6A1D36-4A5A-7851-0BF4-2D99A7B7689C";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" 1.0157184600830078 0.49395108222961426 -2.3410224914550781 ;
	setAttr ".r" -type "double3" -28.794045799501692 78.902543422043834 -26.997642649276539 ;
	setAttr ".s" -type "double3" 1 0.99999999999999978 0.99999999999999944 ;
	setAttr ".jo" -type "double3" 7.6869639222743738 11.174619752817863 0.90615369986274596 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "RightHandThumb1" -p "RightHand";
	rename -uid "E4F33FD8-4054-B468-9865-7780F38F3255";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" 0.22283278405666351 0.29607558250427246 -0.1502821296453476 ;
	setAttr ".r" -type "double3" 1.9878466759146981e-14 -6.3611093629270367e-15 1.2722218725854065e-14 ;
	setAttr ".s" -type "double3" 1 0.99999999999999922 0.99999999999999922 ;
	setAttr ".jo" -type "double3" -29.475497163413088 32.900090940491687 69.720393159077716 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "RightHandThumb2" -p "RightHandThumb1";
	rename -uid "464E47B7-4121-2EB9-1BDA-F8A8E7C1EC39";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" 0.42608547210693359 -0.34906959533691406 0.0039159255102276802 ;
	setAttr ".r" -type "double3" -1.5902773407317584e-14 3.1805546814635176e-15 3.1805546814635164e-15 ;
	setAttr ".s" -type "double3" 0.99999999999999989 0.99999999999999989 1.0000000000000002 ;
	setAttr ".jo" -type "double3" 5.6129509421858437 -1.2138334239203571e-15 -6.8316546525344192e-16 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "RightHandThumb3" -p "RightHandThumb2";
	rename -uid "16678E0E-48FA-DC81-DB54-F6B1AAA78FEB";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" 0.22495515644550323 -0.2264256626367569 -0.081038042902946472 ;
	setAttr ".r" -type "double3" -3.5311250384401269e-30 2.5444437451708134e-14 -1.5902773407317584e-14 ;
	setAttr ".s" -type "double3" 1 0.99999999999999889 1.0000000000000002 ;
	setAttr ".jo" -type "double3" -10.664470494689054 1.3419755312217564e-15 1.6558834242807196e-15 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "RightHandThumb4" -p "RightHandThumb3";
	rename -uid "836C31C2-4530-8AE9-FAEF-C88CAB68B9DB";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" 0.14592887461185455 -0.13461963832378387 -0.078868955373764038 ;
	setAttr ".r" -type "double3" 1.1131941385122309e-14 1.590277340731758e-15 3.1805546814635168e-15 ;
	setAttr ".s" -type "double3" 0.99999999999999956 0.99999999999999911 0.99999999999999978 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "RightHandIndex1" -p "RightHand";
	rename -uid "A8AFF502-458F-EC2E-204B-99B415DBA97C";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" 1.0810656547546387 0.32102006673812866 0.10031939297914505 ;
	setAttr ".r" -type "double3" -1.4312496066585827e-14 -1.4312496066585827e-14 4.7708320221952775e-15 ;
	setAttr ".s" -type "double3" 1 0.99999999999999933 0.99999999999999989 ;
	setAttr ".jo" -type "double3" -54.340004410035625 12.270865921099803 51.938231833832511 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "RightHandIndex2" -p "RightHandIndex1";
	rename -uid "E439EE7E-437E-A814-3C26-DFBFA4030840";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" 0.3097633421421051 -0.25808489322662354 -0.21861594915390015 ;
	setAttr ".r" -type "double3" -1.2722218725854067e-14 7.9513867036587903e-15 -1.5902773407317584e-14 ;
	setAttr ".s" -type "double3" 0.99999999999999933 0.999999999999999 1 ;
	setAttr ".jo" -type "double3" 8.1091683935448273 -3.1007829969969151e-15 -7.8342429935816771e-16 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "RightHandIndex3" -p "RightHandIndex2";
	rename -uid "6C1D12CF-4742-9106-D9CD-36B9E593AB62";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" 0.21773882210254669 -0.15750084817409515 -0.11007152497768402 ;
	setAttr ".r" -type "double3" -1.5902773407317584e-15 -6.3611093629270335e-15 -1.5902773407317584e-15 ;
	setAttr ".s" -type "double3" 0.99999999999999978 0.99999999999999922 1.0000000000000002 ;
	setAttr ".jo" -type "double3" 4.9429679827660413 -1.7754081138037507e-15 -2.1391078622073239e-16 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "RightHandIndex4" -p "RightHandIndex3";
	rename -uid "ACE19DBD-4220-2CE3-B4DD-BDA7C5144224";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" 0.14613306522369385 -0.11168024688959122 -0.064504772424697876 ;
	setAttr ".r" -type "double3" -3.1805546814635168e-15 1.7655625192200634e-31 6.3611093629270335e-15 ;
	setAttr ".s" -type "double3" 0.99999999999999922 0.99999999999999922 0.99999999999999944 ;
	setAttr ".jo" -type "double3" 2.2588727439225502e-06 -7.5235575900030624e-22 -1.4830725161448531e-29 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "RightHandMiddle1" -p "RightHand";
	rename -uid "4E728678-4C8E-3081-0092-55806275E3E2";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" 1.0785050392150879 0.034958526492118835 0.15034280717372894 ;
	setAttr ".r" -type "double3" -3.5311250384401269e-31 6.3611093629270335e-15 -6.3611093629270335e-15 ;
	setAttr ".s" -type "double3" 0.99999999999999911 0.999999999999999 0.99999999999999967 ;
	setAttr ".jo" -type "double3" -54.483941942644428 7.2186227024986103 48.338778796706833 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "RightHandMiddle2" -p "RightHandMiddle1";
	rename -uid "AEBD0E4F-4E6D-F4AE-6375-D2AB81311D83";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" 0.33759376406669617 -0.25706186890602112 -0.33029472827911377 ;
	setAttr ".r" -type "double3" 9.5416640443905487e-15 -6.3611093629270351e-15 1.2722218725854067e-14 ;
	setAttr ".s" -type "double3" 0.99999999999999956 0.99999999999999978 1.0000000000000002 ;
	setAttr ".jo" -type "double3" 9.8457880476545299 -3.3048831087362453e-16 6.5640907655392121e-16 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "RightHandMiddle3" -p "RightHandMiddle2";
	rename -uid "F32A17FC-4209-03A9-2FB0-BB832219D5F3";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" 0.22614987194538116 -0.21898166835308075 -0.18143938481807709 ;
	setAttr ".r" -type "double3" 1.9083328088781101e-14 -3.1805546814635183e-15 9.5416640443905503e-15 ;
	setAttr ".s" -type "double3" 0.99999999999999933 0.99999999999999911 0.99999999999999978 ;
	setAttr ".jo" -type "double3" -5.4925175059611062 -2.1904288744647733e-17 -4.5664380699550182e-16 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "RightHandMiddle4" -p "RightHandMiddle3";
	rename -uid "3E971FC9-4B88-2CF9-1612-6E92679243CC";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" 0.13691829144954681 -0.12145961821079254 -0.12203862518072128 ;
	setAttr ".r" -type "double3" -2.5444437451708134e-14 -2.3854160110976374e-14 6.3611093629270391e-15 ;
	setAttr ".s" -type "double3" 0.99999999999999978 0.99999999999999911 1 ;
	setAttr ".jo" -type "double3" 2.0913097891518739e-06 -2.9022756142598666e-23 1.4511376694160566e-22 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "RightHandPinky1" -p "RightHand";
	rename -uid "56AC2258-475A-8ECF-7B8D-DAA8CBA0F22F";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" 0.88035023212432861 -0.43559479713439941 -0.076589874923229218 ;
	setAttr ".r" -type "double3" -1.2722218725854061e-14 6.3611093629270304e-15 1.590277340731757e-15 ;
	setAttr ".s" -type "double3" 0.99999999999999956 0.99999999999999911 0.99999999999999944 ;
	setAttr ".jo" -type "double3" -50.874716436475595 2.8896715398843735 45.33596884575028 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "RightHandPinky2" -p "RightHandPinky1";
	rename -uid "B9CC9A53-46DF-3271-7B62-46AC5A42508A";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" 0.14971138536930084 -0.20856960117816925 -0.18733477592468262 ;
	setAttr ".r" -type "double3" -1.272221872585407e-14 -2.2263882770244617e-14 9.5416640443905535e-15 ;
	setAttr ".s" -type "double3" 0.99999999999999978 0.99999999999999956 0.99999999999999989 ;
	setAttr ".jo" -type "double3" 10.914440054754536 7.5451718322052829e-16 1.7432910409820926e-15 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "RightHandPinky3" -p "RightHandPinky2";
	rename -uid "844F33C4-4074-F792-D22E-C484B1DC3D99";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" 0.11144579946994781 -0.13770687580108643 -0.1728767603635788 ;
	setAttr ".r" -type "double3" -1.5902773407317584e-14 4.4139062980501595e-31 3.1805546814635168e-15 ;
	setAttr ".s" -type "double3" 1 0.99999999999999922 0.99999999999999967 ;
	setAttr ".jo" -type "double3" -1.2527693619635065 -1.3209266321734941e-16 -1.5503308316610716e-16 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "RightHandPinky4" -p "RightHandPinky3";
	rename -uid "9E6F6DCB-4FBA-5EC8-7C6B-79A21F0F536A";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" 0.084172271192073822 -0.10113257169723511 -0.13281936943531036 ;
	setAttr ".r" -type "double3" 2.2263882770244621e-14 -2.2263882770244621e-14 -6.3611093629270391e-15 ;
	setAttr ".s" -type "double3" 0.99999999999999956 0.99999999999999922 0.99999999999999944 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "RightHandRing1" -p "RightHand";
	rename -uid "68E9CF87-4A40-FC2C-6A79-CF9605D1CD9E";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" 0.99391978979110718 -0.22022300958633423 0.059673421084880829 ;
	setAttr ".r" -type "double3" -1.5902773407317584e-15 3.1805546814635168e-15 9.5416640443905503e-15 ;
	setAttr ".s" -type "double3" 0.99999999999999944 0.99999999999999889 0.99999999999999933 ;
	setAttr ".jo" -type "double3" -47.755773532410956 4.7328621188666498 46.608564455680238 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "RightHandRing2" -p "RightHandRing1";
	rename -uid "A7313ABE-4117-DCA9-3EB6-9CA93E252E88";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" 0.25749886035919189 -0.27004623413085938 -0.25363162159919739 ;
	setAttr ".r" -type "double3" -9.5416640443905503e-15 6.3611093629270327e-15 -9.5416640443905503e-15 ;
	setAttr ".s" -type "double3" 0.99999999999999989 0.99999999999999978 0.99999999999999989 ;
	setAttr ".jo" -type "double3" 3.648360859185773 6.9111633427422198e-16 -2.3123029329961723e-16 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "RightHandRing3" -p "RightHandRing2";
	rename -uid "0EA3C2A3-47A1-621E-8A65-9984A407C727";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" 0.22397208213806152 -0.19677275419235229 -0.23340600728988647 ;
	setAttr ".r" -type "double3" 1.1131941385122307e-14 -1.5902773407317584e-14 9.5416640443905487e-15 ;
	setAttr ".s" -type "double3" 0.99999999999999989 0.99999999999999845 0.99999999999999978 ;
	setAttr ".jo" -type "double3" -7.4877199512355288 -1.3581539187498739e-15 7.1323873946893604e-16 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "RightHandRing4" -p "RightHandRing3";
	rename -uid "14EA0A2F-4B64-033F-0943-4BB8C71AF815";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" 0.12039526551961899 -0.088519260287284851 -0.13817697763442993 ;
	setAttr ".r" -type "double3" -7.9513867036587919e-15 0 0 ;
	setAttr ".s" -type "double3" 0.99999999999999989 0.99999999999999889 1 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "LeftUpLeg" -p "Hips";
	rename -uid "F09DDFF1-4FFA-411E-763B-24B429447662";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" 1.0791834592819214 -0.011229515075683594 0.011109896004199982 ;
	setAttr ".r" -type "double3" -268.53154093840277 -179.47773878194459 87.72599290588488 ;
	setAttr ".s" -type "double3" 1 0.99999999999999944 0.99999999999999911 ;
	setAttr ".jo" -type "double3" -3.5519386225521301 0.27831977685107023 -175.52535607926603 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "LeftLeg" -p "LeftUpLeg";
	rename -uid "5A1944A1-44A7-8B02-7AE4-E8871F47207C";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" -4.6973485946655273 -0.40154674649238586 -0.23953463137149811 ;
	setAttr ".r" -type "double3" 0.47863593885930583 0.065359969754196182 -7.7757306698452 ;
	setAttr ".s" -type "double3" 0.99999999999999978 1.0000000000000002 0.99999999999999967 ;
	setAttr ".jo" -type "double3" -0.48307782834723234 7.7650260777917871e-19 -0.90147260196649559 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "LeftFoot" -p "LeftLeg";
	rename -uid "7FC44F12-4950-432C-C044-BE9D9A60C57C";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" -4.1945672035217285 0.035181690007448196 -0.10977590084075928 ;
	setAttr ".r" -type "double3" -53.47745989986101 12.775032127519268 3.0277528642772071 ;
	setAttr ".s" -type "double3" 0.99999999999999933 1.0000000000000007 1.0000000000000002 ;
	setAttr ".jo" -type "double3" 62.368592967402456 -0.97783386175021458 0 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "LeftToeBase" -p "LeftFoot";
	rename -uid "BD5CE555-442A-FD70-4969-02AED3A034ED";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" -0.93720012903213501 -1.6549539566040039 -0.14468196034431458 ;
	setAttr ".r" -type "double3" 2.7240886348103137 37.160202169105517 73.954390310943509 ;
	setAttr ".s" -type "double3" 0.99999999999999978 0.99999999999999956 0.99999999999999978 ;
	setAttr ".jo" -type "double3" 33.998699567729446 -12.124778653470196 0 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "LeftToe_End" -p "LeftToeBase";
	rename -uid "A30D91EB-4317-FDA3-1E33-25944A67D57D";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" -0.84598779678344727 -0.055114865303039551 -0.13698071241378784 ;
	setAttr ".r" -type "double3" -2.9817700138720468e-14 -1.2722218725854067e-14 -4.7708320221952744e-15 ;
	setAttr ".s" -type "double3" 1.0000000000000002 1.0000000000000011 1.0000000000000002 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "RightUpLeg" -p "Hips";
	rename -uid "F3367610-40BE-2B71-DC3B-829D56A787F2";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" -1.0792454481124878 -0.011229515075683594 0.011109896004199982 ;
	setAttr ".r" -type "double3" -268.53154093840277 -179.47773878194457 87.725992905884908 ;
	setAttr ".s" -type "double3" 0.99999999999999956 0.99999999999999944 0.99999999999999889 ;
	setAttr ".jo" -type "double3" 176.44806137744766 -0.27831977685107068 175.52535607926606 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "RightLeg" -p "RightUpLeg";
	rename -uid "497A836C-490F-A9E5-0CF2-928E72A76230";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" 4.6973485946655273 0.40154674649238586 0.23953451216220856 ;
	setAttr ".r" -type "double3" 0.47863593885929689 0.065359969754194641 -7.7757306698452036 ;
	setAttr ".s" -type "double3" 0.99999999999999944 0.99999999999999989 0.99999999999999967 ;
	setAttr ".jo" -type "double3" -0.48307782834504864 -6.6002721661230191e-15 -0.90147260196621137 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "RightFoot" -p "RightLeg";
	rename -uid "3C74DAA8-40B5-350C-895A-CC86F2ADAAD1";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" 4.1945672035217285 -0.035181697458028793 0.10977590084075928 ;
	setAttr ".r" -type "double3" -53.477459981111899 12.775032444770229 3.027752496831325 ;
	setAttr ".s" -type "double3" 0.99999999999999956 1.0000000000000002 0.99999999999999956 ;
	setAttr ".jo" -type "double3" 62.368592967400275 -0.97783386175040377 2.0149760426046546e-13 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "RightToeBase" -p "RightFoot";
	rename -uid "04B39FDD-4A9A-1B5E-A9E5-54BC1941868B";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" 0.93720012903213501 1.6549539566040039 0.14468207955360413 ;
	setAttr ".r" -type "double3" 2.7240886042943631 37.160202171221009 73.954390258724715 ;
	setAttr ".s" -type "double3" 1.0000000000000004 0.99999999999999933 0.99999999999999967 ;
	setAttr ".jo" -type "double3" 33.99869956772941 -12.124778653470313 4.8796856499638436e-15 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
createNode joint -n "RightToe_End" -p "RightToeBase";
	rename -uid "5724CCC2-46F3-B55E-9A71-1C91628F5E73";
	addAttr -is true -ci true -h true -k true -sn "filmboxTypeID" -ln "filmboxTypeID" 
		-smn 5 -smx 5 -at "short";
	addAttr -is true -ci true -k true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 
		1 -at "bool";
	setAttr ".t" -type "double3" 0.84598779678344727 0.055114880204200745 0.13698071241378784 ;
	setAttr ".r" -type "double3" 4.9696166897867455e-14 -4.7708320221952759e-15 -1.113194138512231e-14 ;
	setAttr ".s" -type "double3" 1 1.0000000000000007 1.0000000000000004 ;
	setAttr ".ssc" no;
	setAttr ".radi" 0.10000000000000003;
	setAttr -k on ".filmboxTypeID" 5;
select -ne :time1;
	setAttr ".o" 0;
select -ne :hardwareRenderingGlobals;
	setAttr ".otfna" -type "stringArray" 22 "NURBS Curves" "NURBS Surfaces" "Polygons" "Subdiv Surface" "Particles" "Particle Instance" "Fluids" "Strokes" "Image Planes" "UI" "Lights" "Cameras" "Locators" "Joints" "IK Handles" "Deformers" "Motion Trails" "Components" "Hair Systems" "Follicles" "Misc. UI" "Ornaments"  ;
	setAttr ".otfva" -type "Int32Array" 22 0 1 1 1 1 1
		 1 1 1 0 0 0 0 0 0 0 0 0
		 0 0 0 0 ;
	setAttr ".fprt" yes;
	setAttr ".rtfm" 1;
select -ne :renderPartition;
	setAttr -s 2 ".st";
select -ne :renderGlobalsList1;
select -ne :defaultShaderList1;
	setAttr -s 5 ".s";
select -ne :postProcessList1;
	setAttr -s 2 ".p";
select -ne :defaultRenderingList1;
select -ne :standardSurface1;
	setAttr ".bc" -type "float3" 0.40000001 0.40000001 0.40000001 ;
	setAttr ".sr" 0.5;
select -ne :initialShadingGroup;
	setAttr ".ro" yes;
select -ne :initialParticleSE;
	setAttr ".ro" yes;
select -ne :defaultRenderGlobals;
	setAttr ".ren" -type "string" "arnold";
select -ne :defaultResolution;
	setAttr ".pa" 1;
select -ne :defaultColorMgtGlobals;
	setAttr ".cfe" yes;
	setAttr ".cfp" -type "string" "Q:/METAL/softwares/Frameworks/OCIO/aces_1.2/config.ocio";
	setAttr ".vtn" -type "string" "KNTR sRGB (ACES)";
	setAttr ".vn" -type "string" "KNTR sRGB";
	setAttr ".dn" -type "string" "ACES";
	setAttr ".wsn" -type "string" "ACES - ACEScg";
	setAttr ".otn" -type "string" "KNTR sRGB (ACES)";
	setAttr ".potn" -type "string" "KNTR sRGB (ACES)";
select -ne :hardwareRenderGlobals;
	setAttr ".ctrs" 256;
	setAttr ".btrs" 512;
connectAttr "Hips.s" "Spine.is";
connectAttr "Spine.s" "Spine1.is";
connectAttr "Spine1.s" "Spine2.is";
connectAttr "Spine2.s" "Neck.is";
connectAttr "Neck.s" "Head.is";
connectAttr "Head.s" "HeadTop_End.is";
connectAttr "Spine2.s" "LeftShoulder.is";
connectAttr "LeftShoulder.s" "LeftArm.is";
connectAttr "LeftArm.s" "LeftForeArm.is";
connectAttr "LeftForeArm.s" "LeftHand.is";
connectAttr "LeftHand.s" "LeftHandThumb1.is";
connectAttr "LeftHandThumb1.s" "LeftHandThumb2.is";
connectAttr "LeftHandThumb2.s" "LeftHandThumb3.is";
connectAttr "LeftHandThumb3.s" "LeftHandThumb4.is";
connectAttr "LeftHand.s" "LeftHandIndex1.is";
connectAttr "LeftHandIndex1.s" "LeftHandIndex2.is";
connectAttr "LeftHandIndex2.s" "LeftHandIndex3.is";
connectAttr "LeftHandIndex3.s" "LeftHandIndex4.is";
connectAttr "LeftHand.s" "LeftHandMiddle1.is";
connectAttr "LeftHandMiddle1.s" "LeftHandMiddle2.is";
connectAttr "LeftHandMiddle2.s" "LeftHandMiddle3.is";
connectAttr "LeftHandMiddle3.s" "LeftHandMiddle4.is";
connectAttr "LeftHand.s" "LeftHandPinky1.is";
connectAttr "LeftHandPinky1.s" "LeftHandPinky2.is";
connectAttr "LeftHandPinky2.s" "LeftHandPinky3.is";
connectAttr "LeftHandPinky3.s" "LeftHandPinky4.is";
connectAttr "LeftHand.s" "LeftHandRing1.is";
connectAttr "LeftHandRing1.s" "LeftHandRing2.is";
connectAttr "LeftHandRing2.s" "LeftHandRing3.is";
connectAttr "LeftHandRing3.s" "LeftHandRing4.is";
connectAttr "Spine2.s" "RightShoulder.is";
connectAttr "RightShoulder.s" "RightArm.is";
connectAttr "RightArm.s" "RightForeArm.is";
connectAttr "RightForeArm.s" "RightHand.is";
connectAttr "RightHand.s" "RightHandThumb1.is";
connectAttr "RightHandThumb1.s" "RightHandThumb2.is";
connectAttr "RightHandThumb2.s" "RightHandThumb3.is";
connectAttr "RightHandThumb3.s" "RightHandThumb4.is";
connectAttr "RightHand.s" "RightHandIndex1.is";
connectAttr "RightHandIndex1.s" "RightHandIndex2.is";
connectAttr "RightHandIndex2.s" "RightHandIndex3.is";
connectAttr "RightHandIndex3.s" "RightHandIndex4.is";
connectAttr "RightHand.s" "RightHandMiddle1.is";
connectAttr "RightHandMiddle1.s" "RightHandMiddle2.is";
connectAttr "RightHandMiddle2.s" "RightHandMiddle3.is";
connectAttr "RightHandMiddle3.s" "RightHandMiddle4.is";
connectAttr "RightHand.s" "RightHandPinky1.is";
connectAttr "RightHandPinky1.s" "RightHandPinky2.is";
connectAttr "RightHandPinky2.s" "RightHandPinky3.is";
connectAttr "RightHandPinky3.s" "RightHandPinky4.is";
connectAttr "RightHand.s" "RightHandRing1.is";
connectAttr "RightHandRing1.s" "RightHandRing2.is";
connectAttr "RightHandRing2.s" "RightHandRing3.is";
connectAttr "RightHandRing3.s" "RightHandRing4.is";
connectAttr "Hips.s" "LeftUpLeg.is";
connectAttr "LeftUpLeg.s" "LeftLeg.is";
connectAttr "LeftLeg.s" "LeftFoot.is";
connectAttr "LeftFoot.s" "LeftToeBase.is";
connectAttr "LeftToeBase.s" "LeftToe_End.is";
connectAttr "Hips.s" "RightUpLeg.is";
connectAttr "RightUpLeg.s" "RightLeg.is";
connectAttr "RightLeg.s" "RightFoot.is";
connectAttr "RightFoot.s" "RightToeBase.is";
connectAttr "RightToeBase.s" "RightToe_End.is";
// End of creature_04.ma
