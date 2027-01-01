# SPDX-License-Identifier: GPL-3.0-or-later
"""Texts follow the language chosen in Blender. The source is English; other languages are
dictionaries here. Blender translates labels and tooltips itself, t() handles the rest."""
import bpy

SV = {
    'Split 3D models into printable parts with fitted connectors':
        'Dela 3D-modeller i utskrivbara delar med passande kopplingar',
    'Peg': 'Tapp',
    'A peg on one part and a hole in the other': 'Tapp på ena delen och hål i den andra',
    'Loose dowel': 'Lös tapp',
    'Holes in both parts and a separate dowel to print':
        'Hål i båda delarna och en separat tapp att skriva ut',
    'Cylindrical pockets for magnets in both parts': 'Cylindriska fickor för magneter i båda delarna',
    'Ball joint': 'Kulled',
    'Ball and socket, for joints that should move': 'Kula och skål, för leder som ska gå att röra',
    'None': 'Ingen',
    'Flat cut faces to glue': 'Släta snittytor att limma',
    'Head': 'Huvud',
    'Leg 1': 'Ben 1',
    'Leg 2': 'Ben 2',
    'Model': 'Modell',
    'Unit': 'Enhet',
    '1 unit = 1 mm': '1 enhet = 1 mm',
    '1 unit = 1 cm': '1 enhet = 1 cm',
    '1 unit = 1 m': '1 enhet = 1 m',
    'Most common for imported STL files': 'Vanligast för importerade STL-filer',
    "Blender's default": 'Blenders standard',
    'Set printed height': 'Ange färdig höjd',
    'Scale the print to a certain height. Good for AI-generated models with no real size':
        'Skala utskriften till en viss höjd. Bra för AI-genererade modeller utan riktig storlek',
    'Printed height (mm)': 'Färdig höjd (mm)',
    'How tall the whole model will be when printed. Connectors and STL files follow this size':
        'Hur hög hela modellen ska bli utskriven. Kopplingar och STL-filer följer måttet',
    'Printer': 'Skrivare',
    'Custom size': 'Egen storlek',
    'Volume (mm)': 'Volym (mm)',
    'Margin (mm)': 'Marginal (mm)',
    'Kept free around every part when splitting to the printer volume':
        'Lämnas fri runt varje del när modellen delas efter skrivarvolymen',
    'Arms': 'Armar',
    'Legs': 'Ben',
    '0 = at the shoulder, 50 = around the elbow, 90 = at the hand':
        '0 = vid axeln, 50 = ungefär armbågen, 90 = vid handen',
    '0 = at the hip, 50 = around the knee, 90 = at the foot':
        '0 = vid höften, 50 = ungefär knät, 90 = vid foten',
    'Number of parts': 'Antal delar',
    'The most parts that will be suggested': 'Så många delar föreslås som mest',
    'Connector': 'Koppling',
    'Shape': 'Form',
    'Round': 'Rund',
    'Square': 'Fyrkant',
    'Prevents twisting': 'Hindrar vridning',
    'Hexagon': 'Sexkant',
    'Count per joint': 'Antal per skarv',
    '0 = choose automatically': '0 = välj automatiskt',
    'Automatic size': 'Automatisk storlek',
    'Depth (mm)': 'Djup (mm)',
    'Clearance (mm)': 'Glapp (mm)',
    'Gap around the connector. About 0.15–0.25 for FDM and 0.05–0.1 for resin':
        'Luft runt kopplingen. Cirka 0,15–0,25 för FDM och 0,05–0,1 för resin',
    'Magnet diameter (mm)': 'Magnetdiameter (mm)',
    'Magnet height (mm)': 'Magnethöjd (mm)',
    'Step (mm)': 'Steg (mm)',
    'Pull apart': 'Dra isär',
    'Folder': 'Mapp',
    'Only inside the disc': 'Bara innanför skivan',
    'Cut only cross sections that fit fully inside the disc. Off: the plane goes through the whole model':
        'Klyv bara de tvärsnitt som ryms helt i skivan. Av: planet går genom hela modellen',
    'Lasso depth': 'Lassots djup',
    'Front only': 'Det främre',
    'Take what is in front and leave anything separate behind it':
        'Ta det som ligger främst och lämna det som ligger fritt bakom',
    'Everything circled': 'Allt inringat',
    'Cut straight through everything inside the lasso': 'Klyv rakt igenom allt som syns i lassot',
    'To a set depth': 'Till visst djup',
    'Take a plug out of the surface, such as an eye or an emblem':
        'Ta ut en plugg ur ytan, till exempel ett öga eller ett emblem',
    'Measured from the point in the lasso nearest to the viewer':
        'Mätt från den punkt i lassot som ligger närmast betraktaren',
    'Swap peg side': 'Byt sida på tappen',
    'Same as default': 'Som standard',
    'Klyv cuts': 'Klyv snitt',
    'Cut': 'Snitt',
    'Use selected object': 'Använd markerat objekt',
    'Choose the active object as the model to cut': 'Välj det aktiva objektet som modell att klyva',
    'Find head, arms and legs': 'Hitta huvud, armar och ben',
    'Place a cut on every body part. The figure must stand upright. Cuts you have moved yourself stay put':
        'Lägg ett snitt på varje kroppsdel. Figuren ska stå upprätt. Snitt du har flyttat själv ligger kvar',
    'The cuts are in place': 'Snitten är utplacerade',
    'Click to cut': 'Klicka ut snitt',
    'Click the model to place a cut around it right there':
        'Klicka på modellen, så läggs ett snitt runt den just där',
    'Click the model where it should be split. Esc cancels':
        'Klicka på modellen där den ska delas. Esc avbryter',
    'The click missed the model': 'Klicket träffade inte modellen',
    'No clean cut found there, click a little further away':
        'Hittade inget rent snitt där, klicka en bit bort',
    'Find natural seams': 'Hitta naturliga skarvar',
    'Suggest cuts where the model narrows. Works on any kind of model. Cuts you have moved yourself stay put':
        'Föreslå snitt där modellen smalnar av. Fungerar för alla sorters modeller. Snitt du har flyttat själv ligger kvar',
    'No clear seams found. Place the cuts yourself or split to the printer volume':
        'Hittade inga tydliga skarvar. Lägg snitten själv eller dela efter skrivarvolymen',
    'Split to printer volume': 'Dela efter skrivarvolym',
    'Place straight cuts so that every part fits the printer':
        'Lägg raka snitt så att varje del ryms i skrivaren',
    'That would make too many cuts. Is the unit right?':
        'Det skulle bli för många snitt. Stämmer enheten?',
    'The model already fits the printer': 'Modellen ryms redan i skrivaren',
    'Add plane': 'Lägg till plan',
    'Add a cutting plane in the middle of the model, to move and rotate as usual':
        'Lägg ett snittplan mitt i modellen, att flytta och vrida som vanligt',
    'Direction': 'Riktning',
    'Cut from selected loop': 'Snitt från markerad slinga',
    'Edit mode: place a cutting disc through the selected points, such as an edge loop':
        'Redigeringsläge: lägg en snittskiva genom de markerade punkterna, till exempel en kantslinga',
    'Select at least three points': 'Markera minst tre punkter',
    'The points lie on a straight line': 'Punkterna ligger på en rät linje',
    'Seam': 'Söm',
    'Draw cut': 'Rita snitt',
    'Drag with the left mouse button across the model. Esc cancels':
        'Dra med vänster musknapp tvärs över modellen. Esc avbryter',
    'Straight line': 'Rak linje',
    'A straight cut along the line': 'Ett rakt snitt längs linjen',
    'Free seam': 'Fri söm',
    'A curved cut along the stroke': 'Ett böjt snitt längs strecket',
    'Circle what should become its own part': 'Ringa in det som ska bli en egen del',
    'Drag a straight line across the model': 'Dra en rak linje tvärs över modellen',
    'Draw a curved seam across the model': 'Rita en böjd söm tvärs över modellen',
    '. Esc cancels': '. Esc avbryter',
    'Circle the part': 'Ringa in delen',
    'Drag across the model': 'Dra tvärs över modellen',
    'The stroke was too short': 'Strecket var för kort',
    'Select': 'Välj',
    'Select the object in the 3D view': 'Markera objektet i 3D-vyn',
    'Move along the model': 'Flytta längs modellen',
    'Move the cut one step along the part it sits on. The disc is centred, turned and resized':
        'Flytta snittet ett steg längs den del det sitter på. Skivan centreras, vrids och får rätt storlek',
    'The cut cannot follow the model any further that way. Try a smaller step':
        'Snittet kan inte följa modellen längre åt det hållet. Prova ett mindre steg',
    'Remove cut': 'Ta bort snitt',
    'Remove the cut, or all cuts': 'Ta bort snittet, eller alla snitt',
    'Cut the model at every cut and add the connectors. The original is kept, hidden':
        'Klyv modellen vid alla snitt och lägg in kopplingarna. Originalet sparas dolt',
    'The model was not split. ': 'Modellen blev inte delad. ',
    'Back to the cuts': 'Tillbaka till snitten',
    'Remove the parts and show the original and the cuts again, to adjust and cut anew':
        'Ta bort delarna och visa originalet och snitten igen, för att justera och klyva på nytt',
    'Colour the parts': 'Färga delarna',
    'Switch between one colour per part and material colours in the 3D view':
        'Växla mellan en färg per del och materialfärger i 3D-vyn',
    'Export STL': 'Exportera STL',
    'Choose a folder and save every part there as its own STL file in millimetres. Files with the same name are overwritten':
        'Välj en mapp och spara varje del där som en egen STL-fil i millimeter. Filer med samma namn skrivs över',
    'Choose a folder, or save the Blender file first': 'Välj en mapp, eller spara Blender-filen först',
    '1. Model': '1. Modell',
    'Too big for the printer': 'För stor för skrivaren',
    '2. Cuts': '2. Snitt',
    'Remove all': 'Ta bort alla',
    'Outward': 'Utåt',
    'Inward': 'Inåt',
    'The line crosses itself, draw it again': 'Linjen korsar sig själv, rita om den',
    'Line': 'Linje',
    'Draw around': 'Rita runt',
    'Draw at least three points around the model': 'Rita minst tre punkter runt modellen',
    'Neck': 'Hals',
    'Pin': 'Stift',
    'Base': 'Sockel',
    'Find neck and pin': 'Hitta hals och stift',
    'For busts: one cut at the neck and one where the pin from the base meets the body. The bust must stand upright':
        'För byster: ett snitt vid halsen och ett där stiftet från sockeln möter kroppen. Bysten ska stå upprätt',
    'More cutting tools': 'Fler snittverktyg',
    '3. Connectors': '3. Kopplingar',
    'Support Klyv': 'Stöd Klyv',
    'Help keep Klyv free': 'Håll Klyv gratis',
    '4. Cut and export': '4. Klyv och exportera',
    'Cut again': 'Klyv igen',
    'body': 'kropp',
    'The object has no faces': 'Objektet har inga ytor',
    'The model had holes that were repaired': 'Modellen hade hål som lagades',
    'The model is not fully watertight, check the parts':
        'Modellen är inte helt tät, kontrollera delarna',
    'The normals were corrected': 'Normalerna rättades',
    'A cut passed through a leaking area': 'Ett snitt passerade ett otätt område',
    'One cut face was uneven and was simplified': 'En snittyta var ojämn och fick en förenklad yta',
    'The drawn seam crosses itself, draw it again': 'Den ritade sömmen korsar sig själv, rita om den',
    'The lasso crosses itself, draw it again': 'Lassot korsar sig själv, rita om det',
    '. The disc must enclose the whole cross section': '. Skivan måste omsluta hela tvärsnittet',
    'A lassoed part slides straight in and got no connector, glue it':
        'En lassodel skjuts rakt in och fick ingen koppling, limma den',
    'The model is too thin to analyse': 'Modellen är för tunn för att analyseras',
    'Draw a cut on the surface, all the way around. Drag or click, turn the view with the middle button and carry on. End at the starting point or press Enter':
        'Rita ett snitt på ytan, hela vägen runt. Dra eller klicka, vrid vyn med mittknappen och fortsätt. Sluta vid startpunkten eller tryck Enter',
    'Drag or click on the surface. Turn with the middle button and carry on. Starting point or Enter: done. Backspace: undo. Esc cancels':
        'Dra eller klicka på ytan. Vrid med mittknappen och fortsätt. Startpunkten eller Enter: klar. Backsteg: ångra. Esc avbryter',
    'Could not find {}. Press Click and cut there by hand': 'Hittade inte {}. Tryck Klicka och klyv där för hand',
    'The model was under 1 cm. Printed height was set to {:.0f} mm, change it under Size and printer':
        'Modellen var under 1 cm stor. Färdig höjd sattes till {:.0f} mm, ändra under Storlek och skrivare',
    '{} cuts suggested': '{} snitt föreslagna',
    '{} cuts added': '{} snitt tillagda',
    'part {:02d}': 'del {:02d}',
    'peg {:02d}': 'tapp {:02d}',
    '{} parts, {} connectors': '{} delar, {} kopplingar',
    'Could not save: {}': 'Kunde inte spara: {}',
    '{} STL files saved in {}': '{} STL-filer sparade i {}',
    'Plane {}': 'Plan {}',
    ': the cut did not free a part (ring shape?)':
        ': snittet räckte inte för att lossa en del (ringform?)',
    ': check the cut face': ': kontrollera snittytan',
    ': missed the model': ': träffade inte modellen',
    '{} joint(s) were too small for a connector': '{} skarv(ar) var för små för en koppling',
    'Part {:02d}: a connector could not be added': 'Del {:02d}: en koppling kunde inte läggas in',
    'Part {:02d}: check the connector': 'Del {:02d}: kontrollera kopplingen',
    'Cut model': 'Klyv modellen',
    'Use {}': 'Använd {}',
    'Click the object you want to split': 'Klicka på objektet du vill dela',
    'Very small. Set the printed height under Size and printer': 'Mycket liten. Ange färdig höjd under Storlek och skrivare',
    'Too big for the printer in one piece': 'För stor för skrivaren i ett stycke',
    'Size and printer': 'Storlek och skrivare',
    'Suggest cuts': 'Föreslå snitt',
    'Or cut by hand:': 'Eller klyv för hand:',
    'Click': 'Klicka',
    'Around': 'Runt',
    'Chosen cut': 'Valt snitt',
    'Adjust': 'Justera',
    'Leaks, check it before printing': 'Otät, kontrollera före utskrift',
    'What to split': 'Vad ska delas',
    'Any model': 'Valfri',
    'Figure': 'Figur',
    'Bust': 'Byst',
    'Any kind of model. Cuts where it narrows': 'Alla sorters modeller. Snitt där den smalnar av',
    'A standing figure. Cuts off head, arms and legs': 'En stående figur. Delar av huvud, armar och ben',
    'A bust. Cuts at the neck and where the pin from the base meets the body': 'En byst. Snitt vid halsen och där stiftet från sockeln möter kroppen',
    'Follow an edge': 'Följ en kant',
    'Edge': 'Kant',
    'Click a crease or an edge, such as where the neck meets the collar. The line is followed all the way around, and the cut lies exactly on it': 'Klicka på en skåra eller kant, till exempel där halsen möter kragen. Linjen följs hela varvet runt och snittet hamnar exakt på den',
    'Click a crease or an edge. Click again to pull the line to another place. Enter: done. Backspace: undo. Esc cancels': 'Klicka på en skåra eller kant. Klicka igen för att dra linjen till ett annat ställe. Enter: klar. Backsteg: ångra. Esc avbryter',
    'Click a crease or an edge first': 'Klicka på en skåra eller kant först',
    'No line found all the way around from there, click another place': 'Hittade ingen linje hela varvet runt därifrån, klicka på ett annat ställe',
    'This line would also cut through other parts of the model. Backspace: undo. Enter: use it anyway':
        'Den här linjen skulle också skära genom andra delar av modellen. Backsteg: ångra. Enter: använd den ändå',
    'Width (mm)': 'Bredd (mm)',
    'Across the peg. Square and hexagonal pegs are measured from flat side to flat side': 'Tvärs över tappen. Fyrkantiga och sexkantiga tappar mäts från plan sida till plan sida',
    'How deep the hole goes. It is made shorter where the model is too thin': 'Hur djupt hålet går. Det blir grundare där modellen är för tunn',
    'Own size': 'Egen storlek',
    'Give the connectors in this cut a size of their own': 'Ge kopplingarna i det här snittet en egen storlek',
    'Connectors, width × depth:': 'Kopplingar, bredd × djup:',
    ': a {:.1f} mm connector is too big, at most {:.1f} mm fits': ': en koppling på {:.1f} mm är för stor, högst {:.1f} mm får plats',
    'Size for each cut': 'Storlek för varje snitt',
    'Count': 'Antal',
}
LANGUAGES = {"sv": SV}


def t(text):
    """The text in Blender's language, or in English if there is no translation."""
    if not bpy.context.preferences.view.use_translate_interface:
        return text
    return LANGUAGES.get(bpy.app.translations.locale[:2], {}).get(text, text)


def register():
    bpy.app.translations.register(__package__, {
        {"sv": "sv_SE"}[code]: {(ctx, en): text for en, text in words.items() for ctx in ("*", "Operator")}
        for code, words in LANGUAGES.items()})


def unregister():
    bpy.app.translations.unregister(__package__)
