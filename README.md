# IMDb Top 250 TV Series Scraper

Scraper que extrae datos de las **250 mejores series de TV** según IMDb usando Playwright para evasión de WAF.

## Datos extraídos

| Campo | Fuente |
|-------|--------|
| Título original nativo | `originalTitleText` del JSON |
| Año de primera emisión | `releaseYear` del JSON |
| Cantidad de episodios | `episodes.total` del JSON |
| Duración de episodio (min) | `runtime.seconds` del JSON |
| Duración total (min) | Calculado: episodios × duración |

## Características

- **Evasión de WAF**: Bypass automático del CAPTCHA de CloudFront con reintentos
- **Títulos originales**: Extrae el nombre nativo (ej: *Shingeki no kyojin* en vez de *Attack on Titan*)
- **Fallback de duración**: Si la serie no tiene duración en su página, visita los primeros 5 episodios y calcula el promedio
- **Safety net**: Si el WAF bloquea todos los intentos, espera 5s y reintenta automáticamente
- **Barra de progreso**: Muestra el avance en tiempo real

## Instalación

```bash
python -m venv venv
.\venv\Scripts\Activate.ps1   # Windows
pip install pandas tabulate playwright
playwright install chromium
```

## Uso

```bash
python scraper.py
```

Genera `imdb_top_tv_all.csv` ordenado por:
1. Duración Total (ascendente)
2. Año de emisión
3. Duración de episodio
4. Título (alfabético)

## Tests

```bash
pytest test_scraper.py -v
```

## Tecnologías

- **Python 3.11**
- **Playwright** — Automatización de navegador headless
- **Pandas** — Manipulación de datos y exportación CSV
- **BeautifulSoup4** — Parsing HTML auxiliar
