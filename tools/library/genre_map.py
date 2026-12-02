"""Broad genre per album artist (grouping over splitting: Rock, Hip Hop,
Jazz, Folk... rather than Indie Rock, G-Funk, Bop), for the cover flow's
Genre view.

Your own map lives with your library data, outside the repo:
$RB_DATA/genre_map.py (default ~/Music/Rockbox/genre_map.py), a copy of this
file with your artists. It's used when present; otherwise the example below.

    genre_for(artist, album) -> genre
"""
import os

A = {}          # artist (lower case) -> genre


def g(genre, *artists):
    for a in artists:
        A[a.lower()] = genre


# example: a few artists per genre
g('Jazz', 'Miles Davis', 'John Coltrane', 'Charles Mingus')
g('Folk', 'Joni Mitchell', 'John Prine', 'Simon & Garfunkel')
g('Hip Hop', 'A Tribe Called Quest', 'De La Soul', 'MF Doom')
g('Country', 'Johnny Cash', 'Dolly Parton')

# album titles (lower case, substring) that don't follow their artist's genre
OVERRIDE = {
}


def genre_for(artist, album):
    al = (album or '').lower()
    for k, v in OVERRIDE.items():
        if k in al:
            return v
    return A.get((artist or '').lower(), 'Rock')


_mine = os.path.join(os.environ.get("RB_DATA", os.path.expanduser("~/Music/Rockbox")),
                     "genre_map.py")
if os.path.exists(_mine) and os.path.abspath(_mine) != os.path.abspath(__file__):
    _ns = {}
    exec(compile(open(_mine, encoding="utf-8").read(), _mine, "exec"), _ns)
    genre_for = _ns["genre_for"]
