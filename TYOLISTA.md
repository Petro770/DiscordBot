# Työlista

## Satunnaisen kuvan toistuminen

Haara `feature/attachment-image-interpretation`.

- [x] Toista ongelma aineistolla, jossa sama kuva esiintyy useassa viestissä.
- [x] Arvo kuvasisällön perusteella ja kokeile toista sopivaa kuvaa ennen edellisen näyttämistä uudelleen.
- [x] Varmista peräkkäisillä ja samanaikaisilla kyselyillä, että kopiot, poistunut lähdeviesti, yhden kuvan tulos ja epäonnistunut vastaus käsitellään oikein. Tarkistettu SQLite-testikannalla Discord- ja Ollama-vastaukset simuloiden.

Versio 1.5.0 · 30.11.2026. Julkaisun kaikki 77 automaattitestiä läpäisivät.
Kuvahaun osuvuutta arvioidaan palvelimen omalla aineistolla, kun indeksi on kasvanut.

## SoundCloudin aaltokäyrien varjostus

Haara `feature/soundcloud-wave-shading`.

- [x] Piirrä jokaisen taajuuskaistan harjan alle varjo, joka häipyy alaspäin läpinäkyväksi.
- [x] Tarkista esikatseluruutu ja testiraidasta pakatun MP4-videon ruutu.
- [x] Testaa, että varjon peittävyys laskee harjalta peruslinjalle. Kaikki 77 testiä läpäisivät.
