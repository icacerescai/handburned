"""Every sentence the person can read, in English and Spanish."""

from PySide6.QtCore import QLocale

# Each entry is (English, Spanish). Entries ending in .one and .many go together.
WORDS = {
    "language.other": ("Español", "English"),
    "language.name": ("Cambiar a español", "Switch to English"),
    "step.now": ("Step {n} of 3: {name}", "Paso {n} de 3: {name}"),
    "step.choose": ("Music", "Música"),
    "step.disc": ("Disc", "Disco"),
    "step.burn": ("Burn", "Grabar"),
    # Choose
    "choose.title": ("Which music goes on the CD?", "¿Qué música va en el CD?"),
    "choose.hint": (
        "Drop a folder on the disc, or choose it from your PC.",
        "Soltá una carpeta sobre el disco o elegila en tu PC.",
    ),
    "choose.button": ("Choose folder", "Elegir carpeta"),
    "choose.reading": ("Reading the music", "Leyendo la música"),
    "choose.reading.hint": ("This takes a few seconds.", "Tarda unos segundos."),
    "choose.drop": ("Let go to use this folder", "Soltala para usar esta carpeta"),
    "folder.empty": ("There is no music in this folder", "No hay música en esta carpeta"),
    "folder.empty.hint": (
        "Choose a folder that has songs in it, such as MP3, FLAC, WAV or M4A files.",
        "Elegí una carpeta que tenga canciones, como archivos MP3, FLAC, WAV o M4A.",
    ),
    "folder.nested": (
        "The music is one folder further in",
        "La música está una carpeta más adentro",
    ),
    "folder.nested.hint": (
        "Open this folder and choose one of the folders inside. One folder makes one CD.",
        "Abrí esta carpeta y elegí una de las que tiene dentro. Cada carpeta es un CD.",
    ),
    "folder.too_many": ("There are too many songs here", "Aquí hay demasiadas canciones"),
    "folder.too_many.hint": (
        "A CD holds 99 songs at most. Choose a folder with fewer.",
        "En un CD caben 99 canciones como máximo. Elegí una carpeta con menos.",
    ),
    "folder.online": (
        "Some of this music is not on your PC",
        "Parte de esta música no está en tu PC",
    ),
    "folder.online.hint": (
        "{name} is only stored online. Download the folder, then choose it again.",
        "{name} solo está guardada en internet. Descargá la carpeta y elegila otra vez.",
    ),
    "folder.unreadable": ("One song cannot be read", "Una canción no se puede leer"),
    "folder.unreadable.hint": (
        "{name} may be damaged. Take it out of the folder or replace it, then try again.",
        "{name} puede estar dañada. Sacala de la carpeta o cambiala y probá otra vez.",
    ),
    "folder.no_reader": ("A part of this program is missing", "Falta una parte de este programa"),
    "folder.no_reader.hint": ("Install it again.", "Instalalo de nuevo."),
    # Disc
    "disc.title": ("Disc name", "Nombre del disco"),
    "disc.artist": ("Artist", "Artista"),
    "track.title": ("Name of song {n}", "Nombre de la canción {n}"),
    "track.artist": ("Artist of song {n}", "Artista de la canción {n}"),
    "track.leave": ("Leave out {name}", "Dejar fuera {name}"),
    "track.return": ("Put back {name}", "Volver a poner {name}"),
    "songs": ("Songs", "Canciones"),
    "songs.one": ("1 song", "1 canción"),
    "songs.many": ("{n} songs", "{n} canciones"),
    "fit.yes": ("Fits", "Cabe"),
    "fit.yes.hint": ("{songs}. {used} of 80 minutes.", "{songs}. {used} de 80 minutos."),
    "fit.minutes.one": ("1 minute too long", "Sobra 1 minuto"),
    "fit.minutes.many": ("{n} minutes too long", "Sobran {n} minutos"),
    "fit.seconds.one": ("1 second too long", "Sobra 1 segundo"),
    "fit.seconds.many": ("{n} seconds too long", "Sobran {n} segundos"),
    "fit.no.hint": (
        "Leave out songs with the × until it fits.",
        "Dejá fuera canciones con la × hasta que quepa.",
    ),
    "fit.none": ("The disc is empty", "El disco está vacío"),
    "fit.none.hint": ("Put back at least one song.", "Volvé a poner al menos una canción."),
    "disc.burn": ("Burn", "Grabar"),
    "disc.other": ("Choose another folder", "Elegir otra carpeta"),
    "disc.names": (
        "Select a name to correct it. Drag a number to move its song, or press Alt with ↑ ↓.",
        "Seleccioná un nombre para corregirlo. Arrastrá un número para mover su canción (Alt ↑ ↓).",
    ),
    "cd.why": ("A CD only holds Latin letters.", "Un CD solo guarda letras latinas."),
    "cd.missing.one": (
        "{n} name is missing, and the CD will say {names}.",
        "Falta {n} nombre, y el CD dirá {names}.",
    ),
    "cd.missing.many": (
        "{n} names are missing, and the CD will say {names}.",
        "Faltan {n} nombres, y el CD dirá {names}.",
    ),
    "cd.written.one": (
        "The program wrote {n} name in its own way, and it may be wrong.",
        "El programa escribió {n} nombre a su manera, y puede equivocarse.",
    ),
    "cd.written.many": (
        "The program wrote {n} names in its own way, and it may be wrong.",
        "El programa escribió {n} nombres a su manera, y puede equivocarse.",
    ),
    "cd.review": ("Review", "Revisar"),
    "cd.long.one": (
        "{n} long name does not fit whole on a CD, so it will be cut.",
        "{n} nombre largo no entra entero en un CD y quedará cortado.",
    ),
    "cd.long.many": (
        "{n} long names do not fit whole on a CD, so they will be cut.",
        "{n} nombres largos no entran enteros en un CD y quedarán cortados.",
    ),
    "cd.name": ("On the CD", "En el CD"),
    "cd.name.for": ("Name on the CD for {name}", "Nombre en el CD para {name}"),
    "cd.name.empty": (
        "If you leave it empty, the CD will say {name}.",
        "Si lo dejás vacío, el CD dirá {name}.",
    ),
    "cd.name.refused": (
        "This does not fit either. The CD will say {name}",
        "Este tampoco entra. El CD dirá {name}",
    ),
    # The burner and its disc, before burning
    "seen.not_seen": (
        "Windows does not see a CD burner. Check its cable. If it has two USB plugs, connect both.",
        "Windows no ve ninguna grabadora de CD. Revisá el cable. Si tiene dos USB, conectá los "
        "dos.",
    ),
    "seen.stuck": (
        "Windows sees the burner, but it is not working. Connect it again, with both USB plugs "
        "if it has two.",
        "Windows ve la grabadora, pero no funciona. Volvé a conectarla, con los dos USB si los "
        "tiene.",
    ),
    "seen.stuck_usb": (
        "Windows sees a USB device that is not working. If it is the burner, connect it again, "
        "with both USB plugs if it has two.",
        "Windows ve un aparato USB que no funciona. Si es la grabadora, volvé a conectarla, con "
        "los dos USB si los tiene.",
    ),
    "seen.reads_only": (
        "This drive plays CDs but cannot burn them. Connect a CD burner.",
        "Esta unidad lee CD, pero no puede grabarlos. Conectá una grabadora.",
    ),
    "seen.ready": ("{name} ready. Put in a blank CD", "{name} lista. Poné un CD vacío"),
    "seen.ready.nameless": (
        "Burner ready. Put in a blank CD",
        "Grabadora lista. Poné un CD vacío",
    ),
    "seen.reading": ("Looking at the disc", "Mirando el disco"),
    "seen.blank": ("Blank CD, {minutes} minutes", "CD vacío, {minutes} minutos"),
    "seen.small": ("This music needs {minutes}", "Esta música necesita {minutes}"),
    "seen.used": (
        "This CD already has something on it. Put in a blank CD-R",
        "Este CD ya tiene algo grabado. Poné un CD-R vacío",
    ),
    "seen.rewritable": (
        "This CD is rewritable, and many players cannot read it. Put in a blank CD-R",
        "Este CD es regrabable, y muchos reproductores no lo leen. Poné un CD-R vacío",
    ),
    "seen.other": (
        "This disc is not a blank CD-R. Put in another one",
        "Este disco no es un CD-R vacío. Poné otro",
    ),
    "track.move": (
        "Drag to change the order. With the keyboard, Alt with ↑ or ↓.",
        "Arrastrá para cambiar el orden. Con el teclado, Alt con ↑ o ↓.",
    ),
    "track.moved": ("{name} is now in place {n}", "{name} está ahora en el lugar {n}"),
    "source.exact": ("Lossless, copied exactly", "Sin pérdida, copiada tal cual"),
    "source.lossless": (
        "Lossless, converted once to CD quality",
        "Sin pérdida, convertida una vez a calidad de CD",
    ),
    "source.lossy": (
        "{kinds}, at the quality of your files",
        "{kinds}, con la calidad de tus archivos",
    ),
    "source.mixed": (
        "Lossless and {kinds}, each at the quality of its file",
        "Sin pérdida y {kinds}, cada canción con la calidad de su archivo",
    ),
    # Burn
    "burn.finding": ("Looking for the burner", "Buscando la grabadora"),
    "burn.finding.hint": (
        "Keep it connected and turned on.",
        "Dejala conectada y encendida.",
    ),
    "burn.choosing": ("Which burner do you want to use?", "¿Qué grabadora querés usar?"),
    "burn.choosing.hint": (
        "More than one is connected to this PC.",
        "Hay más de una conectada a este PC.",
    ),
    "burn.asking": (
        "This burner has no protection against interruptions",
        "Esta grabadora no tiene protección contra interrupciones",
    ),
    "burn.asking.hint": (
        "If the PC falls behind for a moment, the disc is lost. Close other programs first.",
        "Si el PC se atrasa un momento, el disco se pierde. Cerrá antes los otros programas.",
    ),
    "burn.anyway": ("Burn anyway", "Grabar de todos modos"),
    "burn.rehearsing": ("Rehearsing, without writing", "Ensayando, sin grabar"),
    "burn.rehearsing.hint": (
        "This takes as long as the real burn, which comes next.",
        "Tarda lo mismo que la grabación de verdad, que viene después.",
    ),
    "burn.reloading": ("Put the same disc back in", "Volvé a poner el mismo disco"),
    "burn.reloading.hint": (
        "The rehearsal went well. Now comes the real burn.",
        "El ensayo salió bien. Ahora viene la grabación de verdad.",
    ),
    "burn.waiting": ("Put a blank CD in the burner", "Poné un CD vacío en la grabadora"),
    "burn.waiting.hint": (
        "The rest happens by itself, and the disc comes out when it is done.",
        "Lo demás se hace solo, y el disco sale cuando está listo.",
    ),
    "burn.checking": ("Checking the disc", "Revisando el disco"),
    "burn.checking.hint": (
        "Making sure it is blank and has enough room.",
        "Comprobando que esté vacío y que haya espacio.",
    ),
    "burn.preparing": ("Preparing the music", "Preparando la música"),
    "burn.prepare_song": ("Song {n} of {total}: {name}", "Canción {n} de {total}: {name}"),
    "burn.song": ("Burning song {n} of {total}", "Grabando la canción {n} de {total}"),
    "burn.unnamed": ("Song {n}", "Canción {n}"),
    "burn.left.one": (
        "About 1 minute left. Leave the burner connected.",
        "Queda cerca de 1 minuto. Dejá la grabadora conectada.",
    ),
    "burn.left.many": (
        "About {n} minutes left. Leave the burner connected.",
        "Quedan unos {n} minutos. Dejá la grabadora conectada.",
    ),
    "burn.left.less": (
        "Less than a minute left. Leave the burner connected.",
        "Queda menos de un minuto. Dejá la grabadora conectada.",
    ),
    "burn.verifying": ("Checking the result", "Revisando el resultado"),
    "burn.verifying.hint": (
        "Reading the disc to compare where each song begins.",
        "Leyendo el disco para comparar dónde empieza cada canción.",
    ),
    "burn.ejecting": ("Opening the tray", "Abriendo la bandeja"),
    "burn.ejecting.hint": ("Your CD is coming out.", "Tu CD está saliendo."),
    "burn.ready": ("Your CD is ready", "Tu CD está listo"),
    "burn.ready.hint": (
        "{songs}, each in its place. Take it out and play it.",
        "{songs}, cada una en su lugar. Sacalo y ponelo a sonar.",
    ),
    "burn.stop": ("Cancel", "Cancelar"),
    "burn.stay": (
        "The CD is still burning. Closing now would ruin it, so the window stays open.",
        "El CD se está grabando. Cerrar ahora lo arruinaría, así que la ventana sigue abierta.",
    ),
    "burn.stay.rehearsing": (
        "The rehearsal cannot be cut short, so the window stays open until it ends.",
        "El ensayo no se puede cortar, así que la ventana sigue abierta hasta que termine.",
    ),
    "burn.stay.closing": (
        "The CD is almost ready. The window stays open until the burner lets it go.",
        "El CD está casi listo. La ventana sigue abierta hasta que la grabadora lo suelte.",
    ),
    "note.no_names": (
        "This burner cannot write names on a CD, so a player will only show numbers.",
        "Esta grabadora no puede poner nombres en un CD, así que el reproductor solo mostrará "
        "números.",
    ),
    "note.tray": (
        "The tray did not open by itself. Press the button on the burner.",
        "La bandeja no se abrió sola. Presioná el botón de la grabadora.",
    ),
    "burn.again": ("Burn another copy", "Grabar otra copia"),
    "burn.new": ("Make a different CD", "Hacer otro CD"),
    "burn.retry": ("Try again", "Probar otra vez"),
    "burn.back": ("Back to the songs", "Volver a las canciones"),
    "burn.details": ("Show technical details", "Ver detalles técnicos"),
    "burn.details.hide": ("Hide technical details", "Ocultar detalles técnicos"),
    "speed.label": ("Burning speed", "Velocidad de grabación"),
    "speed.auto": ("Automatic", "Automática"),
    "speed.auto.known": ("Automatic, {n}x", "Automática, {n}x"),
    "speed.before": (
        "It is chosen when the disc is in, from what the burner offers for it.",
        "Se elige cuando el disco está puesto, según lo que ofrece la grabadora para él.",
    ),
    "speed.why": (
        "For this disc the burner offers {speeds}. About half of the fastest leaves some margin.",
        "Para este disco la grabadora ofrece {speeds}. Cerca de la mitad de la más rápida deja "
        "margen.",
    ),
    "speed.unknown": (
        "The burner did not say which speeds suit this disc, so it chooses by itself.",
        "La grabadora no dijo qué velocidades le van a este disco, así que elige ella.",
    ),
    "rehearse": ("Rehearse first, without writing", "Ensayar antes, sin grabar"),
    "rehearse.hint": (
        "It takes twice as long. Useful with a burner you do not trust yet.",
        "Tarda el doble. Sirve con una grabadora en la que todavía no confiás.",
    ),
    "record.open": ("Open the record", "Abrir el registro"),
    "log": ("What the programs say", "Lo que dicen los programas"),
    "problem.missing": ("A part of this program is missing", "Falta una parte de este programa"),
    "problem.missing.hint": ("Install it again.", "Instalalo de nuevo."),
    "problem.no_answer": ("The burner does not answer", "La grabadora no responde"),
    "problem.no_answer.hint": (
        "Disconnect it and connect it again. Close other programs that burn discs. Then try again.",
        "Desconectala y volvé a conectarla. Cerrá otros programas que graben discos. "
        "Después probá otra vez.",
    ),
    "problem.no_burner": ("No CD burner found", "No se encontró la grabadora"),
    "problem.no_burner.hint": (
        "Connect it to the PC. If its cable has two USB plugs, use both. Then try again.",
        "Conectala al PC. Si su cable tiene dos USB, usá los dos. Después probá otra vez.",
    ),
    "problem.not_blank": ("This CD already has something on it", "Este CD ya tiene algo grabado"),
    "problem.not_blank.hint": (
        "Nothing on it was changed. Put in a blank CD-R and try again.",
        "No se cambió nada en él. Poné un CD-R vacío y probá otra vez.",
    ),
    "problem.rewritable": ("This is a rewritable CD", "Este CD es regrabable"),
    "problem.rewritable.hint": (
        "Many CD players cannot play them. Nothing on it was changed. Put in a blank CD-R and "
        "try again.",
        "Muchos reproductores no los leen. No se cambió nada en él. Poné un CD-R vacío y probá "
        "otra vez.",
    ),
    "problem.not_cdr": ("This disc is not a blank CD-R", "Este disco no es un CD-R vacío"),
    "problem.not_cdr.hint": (
        "It may be a DVD, or the burner cannot read it. Nothing was written. Put in a blank CD-R "
        "and try again.",
        "Puede ser un DVD, o la grabadora no logra leerlo. No se grabó nada. Poné un CD-R vacío "
        "y probá otra vez.",
    ),
    "problem.changed": (
        "The disc is not the one that was here before",
        "El disco no es el que estaba antes",
    ),
    "problem.changed.hint": (
        "Nothing was written. Put in a blank CD-R and try again.",
        "No se grabó nada. Poné un CD-R vacío y probá otra vez.",
    ),
    "problem.song": ("One song cannot be read", "Una canción no se puede leer"),
    "problem.song.hint": (
        "{name} may be damaged. Nothing was written. Leave it out or replace its file, then try "
        "again.",
        "{name} puede estar dañada. No se grabó nada. Dejala fuera o cambiá su archivo y probá "
        "otra vez.",
    ),
    "problem.short_song": ("One song is too short", "Una canción es demasiado corta"),
    "problem.short_song.hint": (
        "{name} lasts less than 4 seconds, and a CD does not allow that. Leave it out and try "
        "again.",
        "{name} dura menos de 4 segundos, y un CD no lo permite. Dejala fuera y probá otra vez.",
    ),
    "problem.no_room": ("Your PC is short of space", "A tu PC le falta espacio"),
    "problem.no_room.hint": (
        "Preparing the music needs {name} GB free for a few minutes. Make room and try again.",
        "Preparar la música necesita {name} GB libres por unos minutos. Hacé espacio y probá "
        "otra vez.",
    ),
    "problem.disk_full": ("Your PC ran out of space", "Tu PC se quedó sin espacio"),
    "problem.disk_full.hint": (
        "It happened while preparing {name}. Nothing was written. Make room and try again.",
        "Pasó mientras se preparaba {name}. No se grabó nada. Hacé espacio y probá otra vez.",
    ),
    "problem.prepare": ("The music could not be prepared", "No se pudo preparar la música"),
    "problem.prepare.hint": (
        "Nothing was written. Try again. If it happens again, the technical details say why.",
        "No se grabó nada. Probá otra vez. Si vuelve a pasar, los detalles técnicos dicen por qué.",
    ),
    "problem.refused": ("The burner refused to start", "La grabadora no quiso empezar"),
    "problem.refused.hint": (
        "Nothing was written. Disconnect it, connect it again and try again.",
        "No se grabó nada. Desconectala, volvé a conectarla y probá otra vez.",
    ),
    "problem.rehearsal": ("The rehearsal went wrong", "El ensayo salió mal"),
    "problem.rehearsal.hint": (
        "Nothing was written. Choose a slower speed in the technical details and try again.",
        "No se grabó nada. Elegí una velocidad más lenta en los detalles técnicos y probá otra "
        "vez.",
    ),
    "problem.small_disc": (
        "This CD is too small for the music",
        "Este CD es pequeño para esta música",
    ),
    "problem.small_disc.hint": (
        "It is still blank. Use an 80-minute CD-R, or leave out some songs.",
        "Sigue vacío. Usá un CD-R de 80 minutos o dejá fuera algunas canciones.",
    ),
    "problem.write": ("The CD could not be finished", "El CD no se pudo terminar"),
    "problem.write.hint": (
        "This disc cannot be used again, but your music is safe. Put in another blank CD-R "
        "and try again.",
        "Este disco ya no sirve, pero tu música está a salvo. Poné otro CD-R vacío "
        "y probá otra vez.",
    ),
    "problem.verify": (
        "The CD was burned, but the check did not finish",
        "El CD se grabó, pero no se pudo revisar",
    ),
    "problem.verify.hint": (
        "It may still be fine. Play the first and the last song. If one fails, burn another copy.",
        "Puede estar bien. Poné la primera y la última canción. Si una falla, grabá otra copia.",
    ),
    "problem.mismatch": (
        "The CD is not as it should be",
        "El CD no quedó como debía",
    ),
    "problem.mismatch.hint": (
        "Some songs do not begin where they should. Put in another blank CD-R and try again.",
        "Algunas canciones no empiezan donde deben. Poné otro CD-R vacío y probá otra vez.",
    ),
    "disc.blank": ("Blank disc", "Disco vacío"),
    "disc.used": ("Disc, {used} of 80 minutes used", "Disco, {used} de 80 minutos ocupados"),
    "disc.burned": ("Disc, {percent} percent burned", "Disco, {percent} por ciento grabado"),
    # Prototype strip
    "sim.label": ("Simulated burner", "Grabadora simulada"),
    "sim.sample": ("Sample that fits", "Ejemplo que cabe"),
    "sim.long": ("Sample that is too long", "Ejemplo que no cabe"),
    "sim.outcome": ("When burning", "Al grabar"),
    "sim.good": ("Everything goes well", "Todo sale bien"),
    "sim.two_burners": ("Two burners connected", "Dos grabadoras conectadas"),
    "sim.unprotected": ("A burner without protection", "Una grabadora sin protección"),
    "sim.no_names": ("A burner that writes no names", "Una grabadora que no pone nombres"),
}

LANGUAGES = ("en", "es")


class Words:
    def __init__(self, language: str | None = None):
        if language is None:
            spanish = QLocale.system().language() == QLocale.Language.Spanish
            language = "es" if spanish else "en"
        self.language = language

    def switch(self) -> None:
        self.language = "en" if self.language == "es" else "es"

    def __call__(self, key: str, **values) -> str:
        return WORDS[key][LANGUAGES.index(self.language)].format(**values)

    def each(self, items: list[str]) -> str:
        """Put things in a sentence: a, b and c."""
        *first, last = items
        both = " and " if self.language == "en" else " y "
        return f"{', '.join(first)}{both}{last}" if first else last

    def count(self, key: str, n: int, **values) -> str:
        return self(f"{key}.{'one' if n == 1 else 'many'}", n=n, **values)
