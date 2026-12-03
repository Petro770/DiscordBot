# Työlista

## Satunnaisen kuvan toistuminen

Haara `feature/attachment-image-interpretation`.

- [x] Toista ongelma aineistolla, jossa sama kuva esiintyy useassa viestissä.
- [x] Arvo kuvasisällön perusteella ja kokeile toista sopivaa kuvaa ennen edellisen näyttämistä uudelleen.
- [x] Varmista peräkkäisillä ja samanaikaisilla kyselyillä, että kopiot, poistunut lähdeviesti, yhden kuvan tulos ja epäonnistunut vastaus käsitellään oikein. Tarkistettu SQLite-testikannalla Discord- ja Ollama-vastaukset simuloiden.

Versio 1.5.0 · 30.11.2026. Julkaisun kaikki 77 automaattitestiä läpäisivät.
Kuvahaun osuvuutta arvioidaan palvelimen omalla aineistolla, kun indeksi on kasvanut.


## Instagram-kuvajulkaisun esikatselu

Haara `fix/instagram-post-preview`.

- [x] Toista kirjautumisvirhe `/p/`-linkillä ja varmista, ettei kyselymerkkijono vaikuta tunnistukseen.
- [x] Kerro kirjautumisvaatimuksesta oikein ja käytä julkista esikatselua varalla vain `/p/`-linkeille.
- [x] Varmista julkinen esikatselu, turvalliset CDN-rajat sekä virhepolut testeillä.
