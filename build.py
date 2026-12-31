"""Build both editions of Klyv: dist/klyv-swedish.zip and dist/klyv-english.zip.

The source in klyv/ is Swedish. Texts for the English edition are translated below;
the build stops if a text with a Swedish letter is left untranslated.
"""
import ast, os, re, shutil, sys, zipfile
EN = {
"3D-vyn > Sidopanel (N) > Klyv":"3D View > Sidebar (N) > Klyv","Dela 3D-modeller i utskrivbara delar med passande kopplingar":"Split 3D models into printable parts with fitted connectors",
"Tapp":"Peg","Tapp på ena delen och hål i den andra":"A peg on one part and a hole in the other","Lös tapp":"Loose dowel","Hål i båda delarna och en separat tapp att skriva ut":"Holes in both parts and a separate dowel to print",
"Cylindriska fickor för magneter i båda delarna":"Cylindrical pockets for magnets in both parts","Kulled":"Ball joint","Kula och skål, för leder som ska gå att röra":"Ball and socket, for joints that should move","Ingen":"None","Släta snittytor att limma":"Flat cut faces to glue",
"Huvud":"Head","Ben 1":"Leg 1","Ben 2":"Leg 2","Modell":"Model","Enhet":"Unit","1 enhet = 1 mm":"1 unit = 1 mm","1 enhet = 1 cm":"1 unit = 1 cm","1 enhet = 1 m":"1 unit = 1 m","Vanligast för importerade STL-filer":"Most common for imported STL files","Blenders standard":"Blender's default",
"Ange färdig höjd":"Set printed height","Skala utskriften till en viss höjd. Bra för AI-genererade modeller utan riktig storlek":"Scale the print to a certain height. Good for AI-generated models with no real size",
"Färdig höjd (mm)":"Printed height (mm)","Hur hög hela modellen ska bli utskriven. Kopplingar och STL-filer följer måttet":"How tall the whole model will be when printed. Connectors and STL files follow this size",
"Skrivare":"Printer","Egen storlek":"Custom size","Volym (mm)":"Volume (mm)","Marginal (mm)":"Margin (mm)","Lämnas fri runt varje del när modellen delas efter skrivarvolymen":"Kept free around every part when splitting to the printer volume",
"Armar":"Arms","Ben":"Legs","Arm":"Arms","0 = vid axeln, 50 = ungefär armbågen, 90 = vid handen":"0 = at the shoulder, 50 = around the elbow, 90 = at the hand","0 = vid höften, 50 = ungefär knät, 90 = vid foten":"0 = at the hip, 50 = around the knee, 90 = at the foot",
"Antal delar":"Number of parts","Så många delar föreslås som mest":"The most parts that will be suggested","Koppling":"Connector","Form":"Shape","Rund":"Round","Fyrkant":"Square","Hindrar vridning":"Prevents twisting","Sexkant":"Hexagon",
"Antal per skarv":"Count per joint","0 = välj automatiskt":"0 = choose automatically","Automatisk storlek":"Automatic size","Djup (mm)":"Depth (mm)","Glapp (mm)":"Clearance (mm)","Luft runt kopplingen. Cirka 0,15–0,25 för FDM och 0,05–0,1 för resin":"Gap around the connector. About 0.15–0.25 for FDM and 0.05–0.1 for resin",
"Magnetdiameter (mm)":"Magnet diameter (mm)","Magnethöjd (mm)":"Magnet height (mm)","Steg (mm)":"Step (mm)","Dra isär":"Pull apart","Mapp":"Folder","Bara innanför skivan":"Only inside the disc",
"Klyv bara de tvärsnitt som ryms helt i skivan. Av: planet går genom hela modellen":"Cut only cross sections that fit fully inside the disc. Off: the plane goes through the whole model",
"Lassots djup":"Lasso depth","Det främre":"Front only","Ta det som ligger främst och lämna det som ligger fritt bakom":"Take what is in front and leave anything separate behind it","Allt inringat":"Everything circled","Klyv rakt igenom allt som syns i lassot":"Cut straight through everything inside the lasso",
"Till visst djup":"To a set depth","Ta ut en plugg ur ytan, till exempel ett öga eller ett emblem":"Take a plug out of the surface, such as an eye or an emblem","Mätt från den punkt i lassot som ligger närmast betraktaren":"Measured from the point in the lasso nearest to the viewer",
"Byt sida på tappen":"Swap peg side","Som standard":"Same as default","Klyv snitt":"Klyv cuts","Snitt":"Cut",
"Använd markerat objekt":"Use selected object","Välj det aktiva objektet som modell att klyva":"Choose the active object as the model to cut","Hitta huvud, armar och ben":"Find head, arms and legs",
"Lägg ett snitt på varje kroppsdel. Figuren ska stå upprätt. Snitt du har flyttat själv ligger kvar":"Place a cut on every body part. The figure must stand upright. Cuts you have moved yourself stay put",
"Hittade inte ":"Could not find ",". Använd Klicka ut snitt där":". Use Click to cut there","Snitten är utplacerade":"The cuts are in place","Klicka ut snitt":"Click to cut",
"Klicka på modellen, så läggs ett snitt runt den just där":"Click the model to place a cut around it right there","Klicka på modellen där den ska delas. Esc avbryter":"Click the model where it should be split. Esc cancels",
"Klicket träffade inte modellen":"The click missed the model","Hittade inget rent snitt där, klicka en bit bort":"No clean cut found there, click a little further away","Hitta naturliga skarvar":"Find natural seams","Föreslå snitt där modellen smalnar av. Fungerar för alla sorters modeller. Snitt du har flyttat själv ligger kvar":"Suggest cuts where the model narrows. Works on any kind of model. Cuts you have moved yourself stay put",
"Hittade inga tydliga skarvar. Lägg snitten själv eller dela efter skrivarvolymen":"No clear seams found. Place the cuts yourself or split to the printer volume","Dela efter skrivarvolym":"Split to printer volume","Lägg raka snitt så att varje del ryms i skrivaren":"Place straight cuts so that every part fits the printer",
"Det skulle bli för många snitt. Stämmer enheten?":"That would make too many cuts. Is the unit right?","Modellen ryms redan i skrivaren":"The model already fits the printer","Lägg till plan":"Add plane","Lägg ett snittplan mitt i modellen, att flytta och vrida som vanligt":"Add a cutting plane in the middle of the model, to move and rotate as usual",
"Riktning":"Direction","Snitt från markerad slinga":"Cut from selected loop","Redigeringsläge: lägg en snittskiva genom de markerade punkterna, till exempel en kantslinga":"Edit mode: place a cutting disc through the selected points, such as an edge loop",
"Markera minst tre punkter":"Select at least three points","Punkterna ligger på en rät linje":"The points lie on a straight line","Söm":"Seam","Rita snitt":"Draw cut","Dra med vänster musknapp tvärs över modellen. Esc avbryter":"Drag with the left mouse button across the model. Esc cancels",
"Rak linje":"Straight line","Ett rakt snitt längs linjen":"A straight cut along the line","Fri söm":"Free seam","Ett böjt snitt längs strecket":"A curved cut along the stroke","Ringa in det som ska bli en egen del":"Circle what should become its own part","Dra en rak linje tvärs över modellen":"Drag a straight line across the model",
"Rita en böjd söm tvärs över modellen":"Draw a curved seam across the model",". Esc avbryter":". Esc cancels","Ringa in delen":"Circle the part","Dra tvärs över modellen":"Drag across the model","Strecket var för kort":"The stroke was too short","Markera":"Select","Markera objektet i 3D-vyn":"Select the object in the 3D view",
"Flytta längs modellen":"Move along the model","Flytta längs modellen:":"Move along the model:","Flytta snittet ett steg längs den del det sitter på. Skivan centreras, vrids och får rätt storlek":"Move the cut one step along the part it sits on. The disc is centred, turned and resized",
"Snittet kan inte följa modellen längre åt det hållet. Prova ett mindre steg":"The cut cannot follow the model any further that way. Try a smaller step","Ta bort snitt":"Remove cut","Ta bort snittet, eller alla snitt":"Remove the cut, or all cuts",
"Klyv modellen vid alla snitt och lägg in kopplingarna. Originalet sparas dolt":"Cut the model at every cut and add the connectors. The original is kept, hidden","Modellen blev inte delad. ":"The model was not split. ","Tillbaka till snitten":"Back to the cuts",
"Ta bort delarna och visa originalet och snitten igen, för att justera och klyva på nytt":"Remove the parts and show the original and the cuts again, to adjust and cut anew","Färga delarna":"Colour the parts","Växla mellan en färg per del och materialfärger i 3D-vyn":"Switch between one colour per part and material colours in the 3D view",
"Exportera STL":"Export STL","Spara varje del som en egen STL-fil i millimeter. Filer med samma namn skrivs över":"Save every part as its own STL file in millimetres. Files with the same name are overwritten","Välj en mapp, eller spara Blender-filen först":"Choose a folder, or save the Blender file first",
"1. Modell":"1. Model","För liten. Välj Ange färdig höjd":"Too small. Choose Set printed height","Ryms i skrivaren":"Fits the printer","För stor för skrivaren":"Too big for the printer","2. Snitt":"2. Cuts","Hur långt ut på kroppsdelen:":"How far out on the limb:","Ta bort alla":"Remove all","Utåt":"Outward","Inåt":"Inward",
"Linjen korsar sig själv, rita om den":"The line crosses itself, draw it again","Linje":"Line","Rita runt":"Draw around","Rita ett snitt på ytan, hela vägen runt. Dra eller klicka, vrid vyn med mittknappen ":"Draw a cut on the surface, all the way around. Drag or click, turn the view with the middle button ",
"och fortsätt. Sluta vid startpunkten eller tryck Enter":"and carry on. End at the starting point or press Enter","Dra eller klicka på ytan. Vrid med mittknappen och fortsätt. ":"Drag or click on the surface. Turn with the middle button and carry on. ",
"Startpunkten eller Enter: klar. Backsteg: ångra. Esc avbryter":"Starting point or Enter: done. Backspace: undo. Esc cancels","Rita minst tre punkter runt modellen":"Draw at least three points around the model",
"Figurer och byster":"Figures and busts","Hals":"Neck","Stift":"Pin","Sockel":"Base","Hitta hals och stift":"Find neck and pin","För byster: ett snitt vid halsen och ett där stiftet från sockeln möter kroppen. Bysten ska stå upprätt":"For busts: one cut at the neck and one where the pin from the base meets the body. The bust must stand upright","Fler snittverktyg":"More cutting tools","3. Kopplingar":"3. Connectors","Stöd Klyv":"Support Klyv","Håll Klyv gratis":"Help keep Klyv free","4. Klyv och exportera":"4. Cut and export","Klyv igen":"Cut again","otät":"leaks","kropp":"body",
"Objektet har inga ytor":"The object has no faces","Modellen hade hål som lagades":"The model had holes that were repaired","Modellen är inte helt tät, kontrollera delarna":"The model is not fully watertight, check the parts","Normalerna rättades":"The normals were corrected",
"Ett snitt passerade ett otätt område":"A cut passed through a leaking area","En snittyta var ojämn och fick en förenklad yta":"One cut face was uneven and was simplified","Den ritade sömmen korsar sig själv, rita om den":"The drawn seam crosses itself, draw it again","Lassot korsar sig själv, rita om det":"The lasso crosses itself, draw it again",
". Skivan måste omsluta hela tvärsnittet":". The disc must enclose the whole cross section","En lassodel skjuts rakt in och fick ingen koppling, limma den":"A lassoed part slides straight in and got no connector, glue it","Modellen är för tunn för att analyseras":"The model is too thin to analyse",
}
PIECES = [("Modellen var under 1 cm stor. Färdig höjd sattes till ","The model was under 1 cm. Printed height was set to "),(" mm, ändra under Modell"," mm, change it under Model"),
(" snitt föreslagna"," cuts suggested"),(" snitt tillagda"," cuts added"),('f"del {i + 1','f"part {i + 1'),("} tapp {i - len","} peg {i - len"),(" delar, "," parts, "),(' kopplingar"',' connectors"'),("Kunde inte spara: ","Could not save: "),(" STL-filer sparade i "," STL files saved in "),
('f"Plan {a}"','f"Plane {a}"'),(": snittet räckte inte för att lossa en del (ringform?)",": the cut did not free a part (ring shape?)"),(": kontrollera snittytan",": check the cut face"),(": träffade inte modellen",": missed the model"),(" skarv(ar) var för små för en koppling"," joint(s) were too small for a connector"),
('f"Del {i+1','f"Part {i+1'),(": en koppling kunde inte läggas in",": a connector could not be added"),(": kontrollera kopplingen",": check the connector"),
('bl_label = "Klyv"\n','bl_label = "Cut"\n'),('if parts else "Klyv"','if parts else "Cut"')]
os.chdir(os.path.dirname(os.path.abspath(__file__)))
out = 'build/klyv'
shutil.rmtree('build', ignore_errors=True)
os.makedirs(out)
os.makedirs('dist', exist_ok=True)
used = set()
for f in ('__init__','core','auto','figure','bust','loop'):
    s=open(f'klyv/{f}.py').read()
    def lit(m):
        if m.group(1) in EN: used.add(m.group(1)); return '"'+EN[m.group(1)]+'"'
        return m.group(0)
    s=re.sub(r'(?<![f"\w])"([^"\n\\]+)"(?!")',lit,s)
    for a,b in PIECES:
        if a in s: used.add(a); s=s.replace(a,b)
    ast.parse(s)
    bad=[l for l in s.splitlines() if re.search('[åäöÅÄÖ]',l)]
    if bad: sys.exit('\n  '.join([f + '.py: not translated:', *bad]))
    open(f'{out}/{f}.py','w').write(s)
unused = [k for k in [*EN, *(a for a, _ in PIECES)] if k not in used]
if unused:
    print('Translations no longer used:', unused)
shutil.copy('klyv/blender_manifest.toml', out)
FILES = ('blender_manifest.toml', '__init__.py', 'core.py', 'auto.py', 'figure.py', 'bust.py', 'loop.py')
for name, src in (('swedish', 'klyv'), ('english', out)):
    with zipfile.ZipFile(f'dist/klyv-{name}.zip', 'w', zipfile.ZIP_DEFLATED) as z:
        for f in FILES:
            z.write(f'{src}/{f}', f)
        z.write('LICENSE', 'LICENSE')
print('Built dist/klyv-swedish.zip and dist/klyv-english.zip')
