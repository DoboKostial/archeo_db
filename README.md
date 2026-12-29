<h2>The idea</h2>
The 'archeo_db' project is a database layer modeling for a field database of facts of destructive 
archaeological research (excavation research). It is conceptually based on a general analysis of 
research and definition of research entities:

here ENG - https://archeoconsult.org/good-data/good-data-internal/excavation-docu-standard/

here SK - https://archeoconsult.org/good-data/good-data-internal/standard-terenneho-vyskumu-a-jeho-dokumentacie-sk/

It is not a specialized database, but of general use (universal archaeological terain excavation) and created in 
PostgreSQL environment - hence relation standard.

<h2>Architecture</h2>

ArcheoDB is intended to serve as the "central source of truth" regarding the field and documentation data of archaeological excavations. Various applications—such as web apps, mobile apps, and GIS/CAD tools—connect to it for the purpose of entering, editing, and retrieving data; consequently, its underlying infrastructure follows a server-client model. 
<img width="2000" height="1823" alt="diagram_ArcheoDB" src="https://github.com/user-attachments/assets/839e875d-5d0e-4ab9-b01c-c713e82bde52" />


<h2>Features</h2>

* Online database cluster of primary field facts from archaeological research, web access, mobile application, connector to Your prefered GIS/CAD app.
* Comprehensive user administration (RBAC), database management (possibility to choose from multiple projects/databases), backup
* Integrated map projection system and map portal, GIS/CAD integration (access to DB using your GIS/CAD environment)
* Recording of research polygons, stratigraphic units, Harris matrix, sections, geodesy; complete management of image data (photos, photograms, sketches, drawings)
* Analytical module checking data consistency
* Reporting module enabling export of facts to PDF, SQL, MS Excel
* BSD 3-Clause License



Webapp stack is written in python/Flask environment

<h2>How to install (web stack)</h2>

python 3
requirements.txt

<h3>For DEV/TEST</h3>

1. git clone / git pull
2. customize config.py for DB credentials, log/file paths

<h3>PROD environment philosophy:</h3>

1. Flask ---> Gunicorn
2. Gunicorn configured as systemd daemon/service
3. Nginx like a reverse proxy
4. pip install -r requirements.txt
5. virtual environment is ready (python3 -m venv venv)
6. runs locally (flask run or python run.py)
7. config.py is modified for your needs



<h2>Versioning and releases</h2>

A three-number versioning scheme (num.num.num) is used, where:
1. The first number (major version) represents a major architectural change, as well as a change to the database layout (https://github.com/DoboKostial/archeo_db/tree/master/db). In this case, a database migration script will also be required (to migrate existing field databases containing data).
2. The second number represents a functional change that does not affect the database structure.
3. The third number represents minor changes (small functional additions, fixes for reported issues, etc.).

The application version is always specified in `config_template`.

<h2>Language support, i18n, archaeology terminology and thesaurus</h2>

Currently the ArcheoDb is localised to 20 languages (ENG default). If You love to have Your language support, please create terminology glossary here - https://github.com/DoboKostial/archeo_db/tree/master/web_app/app/i18n/ (inspect the structure logic of this folder)

For terminology used in this app I refer to following thesauri and sources:

1. https://harrismatrix.com/
2. http://www.heritagedata.org/
3. https://teater.aiscr.cz/
4. https://www.getty.edu/research/tools/vocabularies/aat/
5. https://pactols.frantiq.fr/
6. https://cidoc-crm.org/
7. https://github.com/ICCD-MiBACT
8. https://vast-lab.org/en/progetti/ariadne/
