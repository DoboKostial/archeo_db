#############################
# app/queries.py
# all SQL queries in app in one file (= called in app by needs)
#############################

_NAVIGATION_ENTITIES = {
    "su": ("tab_sj", "id_sj", True),
    "object": ("tab_object", "id_object", True),
    "polygon": ("tab_polygons", "polygon_name", False),
    "section": ("tab_section", "id_section", True),
    "photo": ("tab_photos", "id_photo", False),
    "photogram": ("tab_photograms", "id_photogram", False),
    "drawing": ("tab_drawings", "id_drawing", False),
    "sketch": ("tab_sketches", "id_sketch", False),
    "find": ("tab_finds", "id_find", True),
    "sample": ("tab_samples", "id_sample", True),
    "point": ("tab_geopts", "id_pts", True),
}


def get_entity_navigation(conn, entity, current_id):
    if entity not in _NAVIGATION_ENTITIES:
        raise ValueError("Unknown entity.")
    table, key, numeric = _NAVIGATION_ENTITIES[entity]
    if numeric:
        current_id = int(current_id)
        if not -(2 ** 31) <= current_id < 2 ** 31:
            raise ValueError("Invalid entity ID.")
    # Identifiers come exclusively from the allowlist. Fetch at most ten indexed
    # neighbours per direction instead of loading a project's entire ID list.
    statement = f"""
        WITH current AS (SELECT {key} AS id FROM {table} WHERE {key} = %s)
        SELECT current.id,
          ARRAY(SELECT {key} FROM {table} WHERE {key} < current.id
                ORDER BY {key} DESC LIMIT 10),
          ARRAY(SELECT {key} FROM {table} WHERE {key} > current.id
                ORDER BY {key} ASC LIMIT 10)
        FROM current
    """
    with conn.cursor() as cur:
        cur.execute(statement, (current_id,))
        row = cur.fetchone()
    if row is None:
        return None
    return {
        "id": row[0],
        "targets": {
            str(direction * distance): neighbours[distance - 1]
            if len(neighbours) >= distance else None
            for direction, neighbours in ((-1, row[1]), (1, row[2]))
            for distance in (1, 10)
        },
    }

#
# here queries for administrative/general purpose section
#
def get_user_password_hash(conn, email):
    with conn.cursor() as cur:
        cur.execute("""
            SELECT password_hash 
            FROM app_users 
            WHERE mail = %s
              AND enabled = true
        """, (email,))
        result = cur.fetchone()
        return result[0] if result else None


def is_user_enabled(conn, email):
    with conn.cursor() as cur:
        cur.execute("""
            SELECT enabled FROM app_users WHERE mail = %s
        """, (email,))
        result = cur.fetchone()
        return result[0] if result else None


def get_user_access_state(conn, email):
    with conn.cursor() as cur:
        cur.execute("""
            SELECT name, group_role, enabled
            FROM app_users
            WHERE mail = %s
        """, (email,))
        return cur.fetchone()


def get_user_name_and_last_login(conn, email):
    with conn.cursor() as cur:
        cur.execute("""
            SELECT name, last_login 
            FROM app_users 
            WHERE mail = %s
        """, (email,))
        return cur.fetchone()


def update_user_password_hash(conn, email, password_hash):
    with conn.cursor() as cur:
        cur.execute("""
            UPDATE app_users
            SET password_hash = %s
            WHERE mail = %s
        """, (password_hash, email))
        conn.commit()


def get_user_name_by_email(conn, email):
    with conn.cursor() as cur:
        cur.execute("""
            SELECT name 
            FROM app_users 
            WHERE mail = %s
        """, (email,))
        result = cur.fetchone()
        return result[0] if result else None


def get_full_user_data(conn, email):
    with conn.cursor() as cur:
        cur.execute("""
            SELECT name, mail, last_login
            FROM app_users
            WHERE mail = %s
        """, (email,))
        return cur.fetchone()


def get_random_citation(conn):
    with conn.cursor() as cur:
        cur.execute("""
            SELECT citation
            FROM random_citation
            ORDER BY RANDOM()
            LIMIT 1
        """)
        result = cur.fetchone()
        return result[0] if result else None


def update_last_login(conn, email):
    with conn.cursor() as cur:
        cur.execute("""
            UPDATE app_users
            SET last_login = CURRENT_DATE
            WHERE mail = %s
        """, (email,))
        conn.commit()


def create_mobile_login_grant(conn, email, token_hash, expires_at):
    with conn.cursor() as cur:
        cur.execute("""
            DELETE FROM mobile_login_grants
            WHERE expires_at <= CURRENT_TIMESTAMP
               OR used_at < CURRENT_TIMESTAMP - INTERVAL '1 day'
               OR (user_mail = %s AND used_at IS NULL)
        """, (email,))
        cur.execute("""
            INSERT INTO mobile_login_grants (token_hash, user_mail, expires_at)
            VALUES (%s, %s, %s)
        """, (token_hash, email, expires_at))
        conn.commit()


# For index/dashboard
def get_pg_version():
    return "SELECT version()"


def get_terrain_db_sizes():
    return """
        SELECT datname, pg_database_size(datname)
        FROM pg_database
        WHERE datname ~ '^[0-9]'
    """


# this is getting user role used for session RBAC
def get_user_role():
    return "SELECT group_role FROM app_users WHERE mail = %s"


# Authors (for <select>)

def list_authors_sql():
    """
    Returns authors' emails for dropdowns.
    """
    return "SELECT mail FROM gloss_personalia ORDER BY mail;"


def list_object_types_sql():
    return "SELECT object_typ FROM gloss_object_type ORDER BY object_typ;"


# -------------------------------------------------------------------
# Admin + SRID helpers (auth_db + terrain_db_template + terrain DBs)
# -------------------------------------------------------------------

def count_app_users_sql():
    return "SELECT COUNT(*) FROM app_users;"


def gis_access_ready_sql():
    return """
        SELECT EXISTS (
            SELECT 1 FROM information_schema.columns
            WHERE table_schema = 'public' AND table_name = 'app_users'
              AND column_name = 'gis_enabled'
        ) AND to_regprocedure('gis_admin.set_password(text, text)') IS NOT NULL;
    """


def list_app_users_sql(gis_available=True):
    gis_column = "gis_enabled" if gis_available else "FALSE AS gis_enabled"
    return f"""
        SELECT name, mail, group_role, enabled, last_login, {gis_column}
        FROM app_users
        ORDER BY name
        LIMIT %s OFFSET %s;
    """


def get_app_user_for_edit_sql():
    return """
        SELECT name, group_role
        FROM app_users
        WHERE mail = %s;
    """


def update_app_user_profile_sql():
    return """
        UPDATE app_users
        SET name = %s,
            group_role = %s
        WHERE mail = %s;
    """


def set_user_gis_access_sql():
    return """
        UPDATE app_users
        SET gis_enabled = %s
        WHERE mail = %s
        RETURNING gis_enabled;
    """


def get_user_gis_access_sql():
    return "SELECT gis_enabled FROM app_users WHERE mail = %s AND enabled = TRUE;"


def set_user_gis_password_sql():
    return "SELECT gis_admin.set_password(%s, %s);"


def upsert_personalia_user_sql():
    return """
        INSERT INTO gloss_personalia (mail, name, group_role)
        VALUES (%s, %s, %s)
        ON CONFLICT (mail) DO UPDATE
        SET name = EXCLUDED.name,
            group_role = EXCLUDED.group_role;
    """


def epsg_exists_in_spatial_ref_sys_sql():
    # Use in terrain_db_template
    return "SELECT 1 FROM spatial_ref_sys WHERE srid = %s;"


def srid_search_exact_sql():
    # q is numeric srid, use in terrain_db_template
    return """
        SELECT
          srid,
          ('EPSG:' || srid::text) || ' — ' || COALESCE(srtext, '') AS label
        FROM spatial_ref_sys
        WHERE srid = %s;
    """


def srid_search_text_sql():
    # q is text, use in terrain_db_template
    return """
        SELECT
          srid,
          ('EPSG:' || srid::text) || ' — ' || COALESCE(srtext, '') AS label
        FROM spatial_ref_sys
        WHERE srtext ILIKE %s
           OR srid::text ILIKE %s
        ORDER BY srid
        LIMIT 20;
    """


def detect_db_srid_typmods_sql():
    # Use in a terrain DB. Detect SRID from geometry typmods.
    return """
        SELECT DISTINCT postgis_typmod_srid(a.atttypmod) AS srid
        FROM pg_attribute a
        JOIN pg_class c ON c.oid = a.attrelid
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE a.attnum > 0
          AND NOT a.attisdropped
          AND a.atttypid = 'geometry'::regtype
          AND postgis_typmod_srid(a.atttypmod) > 0
        ORDER BY srid;
    """


def get_terrain_db_list(conn):
    with conn.cursor() as cur:
        cur.execute("""
            SELECT datname
            FROM pg_database
            WHERE datname ~ '^[0-9]'
              AND datistemplate = false
              AND datallowconn = true
            ORDER BY datname
        """)
        return [row[0] for row in cur.fetchall()]


def get_all_users():
    return """
        SELECT name, mail, group_role, enabled, last_login 
        FROM app_users
        ORDER BY name
    """


def get_enabled_user_name_by_email(conn, email):
    with conn.cursor() as cur:
        cur.execute("""
            SELECT name 
            FROM app_users 
            WHERE mail = %s AND enabled = true
        """, (email,))
        result = cur.fetchone()
        return result[0] if result else None


def get_password_reset_state_for_update(conn, email):
    with conn.cursor() as cur:
        cur.execute("""
            SELECT name, password_hash
            FROM app_users
            WHERE mail = %s AND enabled = true
            FOR UPDATE
        """, (email,))
        return cur.fetchone()


# -------------------------------------------------------------------
# queries for data manipulation in terrain DBs
# SQLs for SUs (stratigraphic units)
# -------------------------------------------------------------------

def count_sj_by_type(sj_typ):
    # this function returns (sql, params), to parametrise securely
    return "SELECT COUNT(*) FROM tab_sj WHERE sj_typ = %s;", (sj_typ,)


def count_sj_by_type_all():
    return """
        SELECT sj_typ, COUNT(*) 
        FROM tab_sj 
        GROUP BY sj_typ;
    """


def count_total_sj():
    return "SELECT COUNT(*) FROM tab_sj;"


def count_objects():
    return "SELECT COUNT(DISTINCT ref_object) FROM tab_sj WHERE ref_object IS NOT NULL;"


def count_sj_without_relation():
    return """
        SELECT COUNT(*) FROM tab_sj s
        LEFT JOIN (
            SELECT ref_sj1 AS sj FROM tab_sj_stratigraphy
            UNION
            SELECT ref_sj2 AS sj FROM tab_sj_stratigraphy
        ) rel ON s.id_sj = rel.sj
        WHERE rel.sj IS NULL;
    """


def get_stratigraphy_relations():
    return "SELECT ref_sj1, relation, ref_sj2 FROM tab_sj_stratigraphy;"


def get_sj_types_and_objects():
    return "SELECT id_sj, sj_typ, ref_object FROM tab_sj;"


def fetch_stratigraphy_relations(conn):
    sql = """
        SELECT ref_sj1, relation, ref_sj2
        FROM tab_sj_stratigraphy;
    """
    with conn.cursor() as cur:
        cur.execute(sql)
        return cur.fetchall()

def list_polygon_names_sql():
    return "SELECT polygon_name FROM tab_polygons ORDER BY polygon_name;"


def list_su_for_media_select_sql():
    """
    Used for Attach graphic documentation section.
    Keep it simple: show last SUs first.
    """
    return """
        SELECT id_sj, COALESCE(sj_typ, ''), COALESCE(description, '')
        FROM tab_sj
        ORDER BY id_sj DESC;
    """


def list_last_su_sql(limit=10):
    return f"""
        SELECT id_sj, COALESCE(sj_typ, ''), COALESCE(description, ''), recorded, COALESCE(author,'')
        FROM tab_sj
        ORDER BY id_sj DESC
        LIMIT {int(limit)};
    """


def list_su_table_sql():
    """
    Detailed SU list for the add/edit page.
    Relation arrays are expressed from the current SU perspective.
    """
    return """
        SELECT
            s.id_sj,
            COALESCE(s.sj_typ, '') AS sj_typ,
            COALESCE(s.description, '') AS description,
            COALESCE(s.interpretation, '') AS interpretation,
            s.recorded,
            COALESCE(s.author, '') AS author,
            COALESCE(s.docu_plan, false) AS docu_plan,
            COALESCE(s.docu_vertical, false) AS docu_vertical,
            COALESCE(s.excav_extent::text, '') AS excav_extent,

            COALESCE(d.deposit_typ, '') AS deposit_typ,
            COALESCE(d.color, '') AS color,
            COALESCE(d.boundary_visibility, '') AS boundary_visibility,
            COALESCE(d."structure", '') AS deposit_structure,
            COALESCE(d.compactness, '') AS compactness,
            COALESCE(d.deposit_removed, '') AS deposit_removed,

            COALESCE(n.negativ_typ, '') AS negativ_typ,
            COALESCE(n.ident_niveau_cut, false) AS ident_niveau_cut,
            COALESCE(n.shape_plan, '') AS shape_plan,
            COALESCE(n.shape_sides, '') AS shape_sides,
            COALESCE(n.shape_bottom, '') AS shape_bottom,

            COALESCE(st.structure_typ, '') AS structure_typ,
            COALESCE(st.construction_typ, '') AS construction_typ,
            COALESCE(st.binder, '') AS binder,
            COALESCE(st.basic_material, '') AS basic_material,
            st.length_m,
            st.width_m,
            st.height_m,

            COALESCE(
              (
                SELECT ARRAY_AGG(x.ref_polygon ORDER BY x.ref_polygon)
                FROM tabaid_sj_polygon x
                WHERE x.ref_sj = s.id_sj
              ),
              ARRAY[]::text[]
            ) AS polygon_names,

            COALESCE(
              (
                SELECT ARRAY_AGG(val ORDER BY val)
                FROM (
                  SELECT r.ref_sj2 AS val
                  FROM tab_sj_stratigraphy r
                  WHERE r.ref_sj1 = s.id_sj AND r.relation = '>'
                  UNION
                  SELECT r.ref_sj1 AS val
                  FROM tab_sj_stratigraphy r
                  WHERE r.ref_sj2 = s.id_sj AND r.relation = '<'
                ) q
              ),
              ARRAY[]::int[]
            ) AS above_ids,

            COALESCE(
              (
                SELECT ARRAY_AGG(val ORDER BY val)
                FROM (
                  SELECT r.ref_sj2 AS val
                  FROM tab_sj_stratigraphy r
                  WHERE r.ref_sj1 = s.id_sj AND r.relation = '<'
                  UNION
                  SELECT r.ref_sj1 AS val
                  FROM tab_sj_stratigraphy r
                  WHERE r.ref_sj2 = s.id_sj AND r.relation = '>'
                ) q
              ),
              ARRAY[]::int[]
            ) AS below_ids,

            COALESCE(
              (
                SELECT ARRAY_AGG(val ORDER BY val)
                FROM (
                  SELECT r.ref_sj2 AS val
                  FROM tab_sj_stratigraphy r
                  WHERE r.ref_sj1 = s.id_sj AND r.relation = '='
                  UNION
                  SELECT r.ref_sj1 AS val
                  FROM tab_sj_stratigraphy r
                  WHERE r.ref_sj2 = s.id_sj AND r.relation = '='
                ) q
              ),
              ARRAY[]::int[]
            ) AS equal_ids,

            jsonb_build_object(
              'photos',
                COALESCE(
                  (
                    SELECT jsonb_agg(x.ref_photo ORDER BY x.ref_photo)
                    FROM tabaid_photo_sj x
                    WHERE x.ref_sj = s.id_sj
                  ),
                  '[]'::jsonb
                ),
              'photograms',
                COALESCE(
                  (
                    SELECT jsonb_agg(x.ref_photogram ORDER BY x.ref_photogram)
                    FROM tabaid_photogram_sj x
                    WHERE x.ref_sj = s.id_sj
                  ),
                  '[]'::jsonb
                ),
              'sketches',
                COALESCE(
                  (
                    SELECT jsonb_agg(x.ref_sketch ORDER BY x.ref_sketch)
                    FROM tabaid_sj_sketch x
                    WHERE x.ref_sj = s.id_sj
                  ),
                  '[]'::jsonb
                ),
              'drawings',
                COALESCE(
                  (
                    SELECT jsonb_agg(x.ref_drawing ORDER BY x.ref_drawing)
                    FROM tabaid_sj_drawings x
                    WHERE x.ref_sj = s.id_sj
                  ),
                  '[]'::jsonb
                )
            ) AS documented_by,
            ARRAY(SELECT ref_fill FROM tabaid_sj_fill WHERE ref_negative=s.id_sj ORDER BY ref_fill) AS fill_ids,
            ARRAY(SELECT ref_negative FROM tabaid_sj_fill WHERE ref_fill=s.id_sj ORDER BY ref_negative) AS negative_ids,
            n.length_m AS negative_length_m, n.width_m AS negative_width_m, n.depth_m AS negative_depth_m
        FROM tab_sj s
        LEFT JOIN tab_sj_deposit d ON d.id_deposit = s.id_sj
        LEFT JOIN tab_sj_negativ n ON n.id_negativ = s.id_sj
        LEFT JOIN tab_sj_structure st ON st.id_structure = s.id_sj
        ORDER BY s.id_sj DESC;
    """


def list_su_attributes_sql():
    """Raw primary-table attributes for the independent read-only SU overview."""
    return """
        SELECT s.id_sj, s.sj_typ, s.description, s.interpretation,
               s.author, s.recorded, s.docu_plan, s.docu_vertical, s.excav_extent, s.ref_object,
               d.deposit_typ, d.color, d.boundary_visibility, d."structure" AS deposit_structure,
               d.compactness, d.deposit_removed,
               n.negativ_typ, n.ident_niveau_cut, n.shape_plan, n.shape_sides, n.shape_bottom,
               st.structure_typ, st.construction_typ, st.binder, st.basic_material,
               st.length_m, st.width_m, st.height_m,
               n.length_m AS negative_length_m, n.width_m AS negative_width_m, n.depth_m AS negative_depth_m
        FROM tab_sj s
        LEFT JOIN tab_sj_deposit d ON d.id_deposit = s.id_sj
        LEFT JOIN tab_sj_negativ n ON n.id_negativ = s.id_sj
        LEFT JOIN tab_sj_structure st ON st.id_structure = s.id_sj
        ORDER BY s.id_sj DESC;
    """


def su_fill_candidates_sql():
    return "SELECT id_sj, sj_typ FROM tab_sj WHERE id_sj = ANY(%s) ORDER BY id_sj FOR KEY SHARE;"


def search_su_fill_options_sql():
    return """
        SELECT id_sj, sj_typ, LEFT(COALESCE(description, ''), 120)
        FROM tab_sj
        WHERE sj_typ::text = ANY(%s) AND id_sj <> %s
          AND id_sj::text LIKE %s
        ORDER BY CASE WHEN id_sj::text = %s THEN 0
                      WHEN id_sj::text LIKE %s THEN 1 ELSE 2 END, id_sj
        LIMIT 21;
    """


def delete_su_fills_sql(is_negative):
    column = "ref_negative" if is_negative else "ref_fill"
    return f"DELETE FROM tabaid_sj_fill WHERE {column}=%s;"


def insert_su_fill_sql():
    return """INSERT INTO tabaid_sj_fill (ref_negative, ref_fill, fill_type)
              VALUES (%s, %s, %s) ON CONFLICT DO NOTHING;"""


def rule_negatives_without_fills_sql():
    return """SELECT s.id_sj FROM tab_sj s WHERE s.sj_typ='negativ'
              AND NOT EXISTS (SELECT 1 FROM tabaid_sj_fill f WHERE f.ref_negative=s.id_sj)
              ORDER BY s.id_sj;"""


def insert_sj_polygon_link_sql():
    """
    Idempotent insert (M:N).
    """
    return """
        INSERT INTO tabaid_sj_polygon (ref_sj, ref_polygon)
        VALUES (%s, %s)
        ON CONFLICT (ref_sj, ref_polygon) DO NOTHING;
    """


def delete_su_sql():
    return "DELETE FROM tab_sj WHERE id_sj=%s;"


def su_exists_sql():
    return "SELECT 1 FROM tab_sj WHERE id_sj = %s;"


def update_su_base_sql():
    return """
        UPDATE tab_sj
        SET
            sj_typ = %s,
            description = NULLIF(%s, ''),
            interpretation = NULLIF(%s, ''),
            author = NULLIF(%s, ''),
            recorded = %s,
            docu_plan = %s,
            docu_vertical = %s,
            excav_extent = %s
        WHERE id_sj = %s;
    """


def delete_su_deposit_sql():
    return "DELETE FROM tab_sj_deposit WHERE id_deposit = %s;"


def delete_su_negativ_sql():
    return "DELETE FROM tab_sj_negativ WHERE id_negativ = %s;"


def delete_su_structure_sql():
    return "DELETE FROM tab_sj_structure WHERE id_structure = %s;"


def insert_su_deposit_sql():
    return """
        INSERT INTO tab_sj_deposit
          (id_deposit, deposit_typ, color, boundary_visibility, "structure", compactness, deposit_removed)
        VALUES
          (%s, NULLIF(%s, ''), NULLIF(%s, ''), NULLIF(%s, ''), NULLIF(%s, ''), NULLIF(%s, ''), NULLIF(%s, ''));
    """


def insert_su_negativ_sql():
    return """
        INSERT INTO tab_sj_negativ
          (id_negativ, negativ_typ, ident_niveau_cut, shape_plan, shape_sides, shape_bottom, length_m, width_m, depth_m)
        VALUES
          (%s, NULLIF(%s, ''), %s, NULLIF(%s, ''), NULLIF(%s, ''), NULLIF(%s, ''), %s, %s, %s);
    """


def negative_dimensions_by_id_sql():
    return "SELECT length_m, width_m, depth_m FROM tab_sj_negativ WHERE id_negativ = %s;"


def insert_su_structure_sql():
    return """
        INSERT INTO tab_sj_structure
          (id_structure, structure_typ, construction_typ, binder, basic_material, length_m, width_m, height_m)
        VALUES
          (%s, NULLIF(%s, ''), NULLIF(%s, ''), NULLIF(%s, ''), NULLIF(%s, ''), %s, %s, %s);
    """


def delete_sj_polygon_links_sql():
    return "DELETE FROM tabaid_sj_polygon WHERE ref_sj = %s;"


def delete_sj_stratigraphy_links_sql():
    return "DELETE FROM tab_sj_stratigraphy WHERE ref_sj1 = %s OR ref_sj2 = %s;"


def insert_sj_stratigraphy_sql():
    return """
        INSERT INTO tab_sj_stratigraphy (ref_sj1, relation, ref_sj2)
        VALUES (%s, %s, %s);
    """



# --- Harris queries ---

def get_all_sj_with_types(conn):
    """Return [(id_sj, sj_typ), ...]."""
    with conn.cursor() as cur:
        cur.execute("SELECT id_sj, sj_typ FROM tab_sj;")
        return cur.fetchall()

def get_sj_with_object_refs(conn):
    """Return [(id_sj, ref_object), ...] only rows with ref_object IS NOT NULL."""
    with conn.cursor() as cur:
        cur.execute("SELECT id_sj, ref_object FROM tab_sj WHERE ref_object IS NOT NULL;")
        return cur.fetchall()

def get_all_objects(conn):
    """Return [(id_object, object_typ, superior_object), ...]."""
    with conn.cursor() as cur:
        cur.execute("SELECT id_object, object_typ, superior_object FROM tab_object;")
        return cur.fetchall()


def harris_su_detail_sql():
    """
    Return one SU detail row for the Harris Matrix modal.
    Params: (id_sj,)
    """
    return """
        SELECT
            s.id_sj,
            COALESCE(s.sj_typ, '') AS sj_typ,
            COALESCE(s.description, '') AS description,
            COALESCE(s.interpretation, '') AS interpretation,
            s.recorded,
            COALESCE(s.author, '') AS author,
            COALESCE(s.docu_plan, false) AS docu_plan,
            COALESCE(s.docu_vertical, false) AS docu_vertical,
            s.excav_extent,
            s.ref_object,

            COALESCE(d.deposit_typ, '') AS deposit_typ,
            COALESCE(d.color, '') AS color,
            COALESCE(d.boundary_visibility, '') AS boundary_visibility,
            COALESCE(d."structure", '') AS deposit_structure,
            COALESCE(d.compactness, '') AS compactness,
            COALESCE(d.deposit_removed, '') AS deposit_removed,

            COALESCE(n.negativ_typ, '') AS negativ_typ,
            COALESCE(n.ident_niveau_cut, false) AS ident_niveau_cut,
            COALESCE(n.shape_plan, '') AS shape_plan,
            COALESCE(n.shape_sides, '') AS shape_sides,
            COALESCE(n.shape_bottom, '') AS shape_bottom,

            COALESCE(st.structure_typ, '') AS structure_typ,
            COALESCE(st.construction_typ, '') AS construction_typ,
            COALESCE(st.binder, '') AS binder,
            COALESCE(st.basic_material, '') AS basic_material,
            st.length_m,
            st.width_m,
            st.height_m,

            COALESCE(
              (
                SELECT ARRAY_AGG(x.ref_polygon ORDER BY x.ref_polygon)
                FROM tabaid_sj_polygon x
                WHERE x.ref_sj = s.id_sj
              ),
              ARRAY[]::text[]
            ) AS polygon_names,

            COALESCE(
              (
                SELECT ARRAY_AGG(val ORDER BY val)
                FROM (
                  SELECT r.ref_sj2 AS val
                  FROM tab_sj_stratigraphy r
                  WHERE r.ref_sj1 = s.id_sj AND r.relation = '>'
                  UNION
                  SELECT r.ref_sj1 AS val
                  FROM tab_sj_stratigraphy r
                  WHERE r.ref_sj2 = s.id_sj AND r.relation = '<'
                ) q
              ),
              ARRAY[]::int[]
            ) AS above_ids,

            COALESCE(
              (
                SELECT ARRAY_AGG(val ORDER BY val)
                FROM (
                  SELECT r.ref_sj2 AS val
                  FROM tab_sj_stratigraphy r
                  WHERE r.ref_sj1 = s.id_sj AND r.relation = '<'
                  UNION
                  SELECT r.ref_sj1 AS val
                  FROM tab_sj_stratigraphy r
                  WHERE r.ref_sj2 = s.id_sj AND r.relation = '>'
                ) q
              ),
              ARRAY[]::int[]
            ) AS below_ids,

            COALESCE(
              (
                SELECT ARRAY_AGG(val ORDER BY val)
                FROM (
                  SELECT r.ref_sj2 AS val
                  FROM tab_sj_stratigraphy r
                  WHERE r.ref_sj1 = s.id_sj AND r.relation = '='
                  UNION
                  SELECT r.ref_sj1 AS val
                  FROM tab_sj_stratigraphy r
                  WHERE r.ref_sj2 = s.id_sj AND r.relation = '='
                ) q
              ),
              ARRAY[]::int[]
            ) AS equal_ids,
            '{}'::jsonb AS documented_by,
            ARRAY(SELECT ref_fill FROM tabaid_sj_fill WHERE ref_negative=s.id_sj ORDER BY ref_fill) AS fill_ids,
            ARRAY(SELECT ref_negative FROM tabaid_sj_fill WHERE ref_fill=s.id_sj ORDER BY ref_negative) AS negative_ids,
            n.length_m AS negative_length_m, n.width_m AS negative_width_m, n.depth_m AS negative_depth_m
        FROM tab_sj s
        LEFT JOIN tab_sj_deposit d ON d.id_deposit = s.id_sj
        LEFT JOIN tab_sj_negativ n ON n.id_negativ = s.id_sj
        LEFT JOIN tab_sj_structure st ON st.id_structure = s.id_sj
        WHERE s.id_sj = %s;
    """
    


 ####
 # Here SQLs for archeo object handling and logic
 ####

# --- Objects queries ---

def q_list_objects_with_sjs(conn):
    """
    Return list of objects with aggregated SU ids:
    [(id_object, object_typ, superior_object, notes, [sj_ids...]), ...]
    """
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT
                o.id_object,
                o.object_typ,
                o.superior_object,
                o.notes,
                COALESCE(
                    ARRAY_AGG(s.id_sj ORDER BY s.id_sj) FILTER (WHERE s.id_sj IS NOT NULL),
                    ARRAY[]::int[]
                ) AS sj_ids
            FROM tab_object o
            LEFT JOIN tab_sj s ON s.ref_object = o.id_object
            GROUP BY o.id_object, o.object_typ, o.superior_object, o.notes
            ORDER BY o.id_object;
            """
        )
        return cur.fetchall()


def q_get_object_with_sjs(conn, id_object: int):
    """
    Return single object:
    (id_object, object_typ, superior_object, notes, [sj_ids...]) or None
    """
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT
                o.id_object,
                o.object_typ,
                o.superior_object,
                o.notes,
                ARRAY(
                    SELECT s.id_sj
                    FROM tab_sj s
                    WHERE s.ref_object = o.id_object
                    ORDER BY s.id_sj
                ) AS sj_ids
            FROM tab_object o
            WHERE o.id_object = %s;
            """,
            (id_object,),
        )
        return cur.fetchone()


def q_object_exists(conn, id_object: int) -> bool:
    with conn.cursor() as cur:
        cur.execute("SELECT 1 FROM tab_object WHERE id_object = %s;", (id_object,))
        return cur.fetchone() is not None


def q_superior_exists(conn, superior_object: int) -> bool:
    with conn.cursor() as cur:
        cur.execute("SELECT 1 FROM tab_object WHERE id_object = %s;", (superior_object,))
        return cur.fetchone() is not None


def q_sj_exists(conn, id_sj: int) -> bool:
    with conn.cursor() as cur:
        cur.execute("SELECT 1 FROM tab_sj WHERE id_sj = %s;", (id_sj,))
        return cur.fetchone() is not None


def q_sj_belongs_to_other_object(conn, id_sj: int, id_object: int) -> bool:
    """
    True if SU is already assigned to a different object.
    """
    with conn.cursor() as cur:
        cur.execute("SELECT ref_object FROM tab_sj WHERE id_sj = %s;", (id_sj,))
        row = cur.fetchone()
        if not row:
            return False
        ref_object = row[0]
        return (ref_object is not None) and (ref_object != id_object)


def q_unassign_sjs_not_in_list(conn, id_object: int, keep_sj_ids: list[int]):
    """
    Set ref_object NULL for SUs currently assigned to id_object but not in keep list.
    """
    with conn.cursor() as cur:
        if keep_sj_ids:
            cur.execute(
                """
                UPDATE tab_sj
                SET ref_object = NULL
                WHERE ref_object = %s
                  AND NOT (id_sj = ANY(%s));
                """,
                (id_object, keep_sj_ids),
            )
        else:
            cur.execute(
                "UPDATE tab_sj SET ref_object = NULL WHERE ref_object = %s;",
                (id_object,),
            )


def q_assign_sjs_to_object(conn, id_object: int, sj_ids: list[int]):
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE tab_sj
            SET ref_object = %s
            WHERE id_sj = ANY(%s);
            """,
            (id_object, sj_ids),
        )


def q_update_object(conn, id_object: int, object_typ: str, superior_object, notes: str):
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE tab_object
            SET object_typ = %s,
                superior_object = %s,
                notes = %s
            WHERE id_object = %s;
            """,
            (object_typ, superior_object, notes, id_object),
        )


def q_delete_object(conn, id_object: int):
    with conn.cursor() as cur:
        cur.execute("DELETE FROM tab_object WHERE id_object = %s;", (id_object,))


def q_has_children(conn, id_object: int) -> bool:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT 1 FROM tab_object WHERE superior_object = %s LIMIT 1;",
            (id_object,),
        )
        return cur.fetchone() is not None


# --- Inhumation grave queries (tab_object_inhum_grave) ---

def q_has_inhum_grave(conn, id_object: int) -> bool:
    """
    True if object has inhumation grave record.
    """
    with conn.cursor() as cur:
        cur.execute(
            "SELECT 1 FROM tab_object_inhum_grave WHERE id_object = %s;",
            (id_object,),
        )
        return cur.fetchone() is not None


def q_get_object_inhum_grave(conn, id_object: int):
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT
              preservation,
              orientation_dir,
              bone_map,
              notes_grave,
              anthropo_present,
              burial_box_type
            FROM tab_object_inhum_grave
            WHERE id_object = %s;
            """,
            (id_object,),
        )
        return cur.fetchone()


def q_upsert_object_inhum_grave(
    conn,
    id_object: int,
    preservation,
    orientation_dir,
    bone_map_json,
    notes_grave,
    anthropo_present: bool,
    burial_box_type,
):
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO tab_object_inhum_grave (
              id_object,
              preservation,
              orientation_dir,
              bone_map,
              notes_grave,
              anthropo_present,
              burial_box_type
            )
            VALUES (%s, %s, %s, %s::jsonb, %s, %s, %s)
            ON CONFLICT (id_object) DO UPDATE SET
              preservation = EXCLUDED.preservation,
              orientation_dir = EXCLUDED.orientation_dir,
              bone_map = EXCLUDED.bone_map,
              notes_grave = EXCLUDED.notes_grave,
              anthropo_present = EXCLUDED.anthropo_present,
              burial_box_type = EXCLUDED.burial_box_type;
            """,
            (
                id_object,
                preservation,
                orientation_dir,
                bone_map_json,
                notes_grave,
                anthropo_present,
                burial_box_type,
            ),
        )


def q_delete_object_inhum_grave(conn, id_object: int):
    with conn.cursor() as cur:
        cur.execute(
            "DELETE FROM tab_object_inhum_grave WHERE id_object = %s;",
            (id_object,),
        )
    


# Here queries for polygons handling
# app/queries/polygons.py
# Centralized SQL helpers for polygons & their media bindings.
# Keep ALL raw SQL here so routes stay clean and testable.

# --------------------------
# Listing / reading polygons
# --------------------------

def get_polygons_list():
    """
    Minimal list for UI.

    Returns:
      id (row_number for display),
      name (polygon_name),
      npoints (sum of vertices in geom_top+geom_bottom),
      srid (from first non-null geom; NULL if SRID=0),
      parent (parent_name),
      allocation_reason (text),
      has_top (saved geometry exists),
      has_bottom (saved geometry exists),
      notes,
      top_ranges,
      bottom_ranges,
      documented_by,
      sj_ids (linked SUs, ordered by ID)
    """
    return """
        SELECT
            ROW_NUMBER() OVER (ORDER BY p.polygon_name) AS id,
            p.polygon_name                              AS name,

            (COALESCE(ST_NPoints(p.geom_top), 0) +
             COALESCE(ST_NPoints(p.geom_bottom), 0))    AS npoints,

            NULLIF(
              ST_SRID(COALESCE(p.geom_top, p.geom_bottom)),
              0
            )                                           AS srid,

            p.parent_name                               AS parent,
            p.allocation_reason::text                   AS allocation_reason,

            (p.geom_top IS NOT NULL)                                           AS has_top,

            (p.geom_bottom IS NOT NULL)                                           AS has_bottom,

            p.notes                                     AS notes,

            COALESCE(
              (
                SELECT jsonb_agg(
                  jsonb_build_object('from', bt.pts_from, 'to', bt.pts_to)
                  ORDER BY bt.pts_from, bt.pts_to
                )
                FROM tab_polygon_geopts_binding_top bt
                WHERE bt.ref_polygon = p.polygon_name
              ),
              '[]'::jsonb
            )                                           AS top_ranges,

            COALESCE(
              (
                SELECT jsonb_agg(
                  jsonb_build_object('from', bb.pts_from, 'to', bb.pts_to)
                  ORDER BY bb.pts_from, bb.pts_to
                )
                FROM tab_polygon_geopts_binding_bottom bb
                WHERE bb.ref_polygon = p.polygon_name
              ),
              '[]'::jsonb
            )                                           AS bottom_ranges,

            jsonb_build_object(
              'photos',
                COALESCE(
                  (
                    SELECT jsonb_agg(x.ref_photo ORDER BY x.ref_photo)
                    FROM tabaid_polygon_photos x
                    WHERE x.ref_polygon = p.polygon_name
                  ),
                  '[]'::jsonb
                ),
              'photograms',
                COALESCE(
                  (
                    SELECT jsonb_agg(x.ref_photogram ORDER BY x.ref_photogram)
                    FROM tabaid_polygon_photograms x
                    WHERE x.ref_polygon = p.polygon_name
                  ),
                  '[]'::jsonb
                ),
              'sketches',
                COALESCE(
                  (
                    SELECT jsonb_agg(x.ref_sketch ORDER BY x.ref_sketch)
                    FROM tabaid_polygon_sketches x
                    WHERE x.ref_polygon = p.polygon_name
                  ),
                  '[]'::jsonb
                )
            )                                           AS documented_by,

            ARRAY(
              SELECT DISTINCT x.ref_sj
              FROM tabaid_sj_polygon x
              WHERE x.ref_polygon = p.polygon_name
              ORDER BY x.ref_sj
            )                                           AS sj_ids

        FROM tab_polygons p
        ORDER BY p.polygon_name;
    """



# ----------------------------------------------------
# CSV/TXT upload -> direct insert of a polygon geometry
# ----------------------------------------------------

def insert_polygon_sql(polygon_name, points, source_epsg):
    """
    Your original helper (kept compatible):
    Builds a single INSERT with the points inlined as ST_MakePoint(x,y).
    NOTE: It currently transforms to 4326; you later normalize SRID in DB
    via set_project_srid/update_geometry_srid, so this is OK.
    """
    return f"""
        INSERT INTO tab_polygons (polygon_name, geom)
        VALUES (
            %s,
            ST_Transform(
                ST_SetSRID(
                    ST_MakePolygon(
                        ST_MakeLine(ARRAY[
                            {','.join([f"ST_MakePoint({x}, {y})" for x, y in points])}
                        ])
                    ),
                    {int(source_epsg)}
                ),
                4326
            )
        );
    """


# ----------------------------------------------------
# Polygons: SQL helpers (manual create + bindings + rebuild)
# ----------------------------------------------------

def insert_polygon_manual_sql():
    return """
        INSERT INTO tab_polygons (polygon_name, parent_name, allocation_reason, notes)
        VALUES (%s, NULLIF(%s,''), %s, NULLIF(%s,''))
        ON CONFLICT (polygon_name)
        DO UPDATE SET
            parent_name = EXCLUDED.parent_name,
            allocation_reason = EXCLUDED.allocation_reason,
            notes = EXCLUDED.notes;
    """

def delete_bindings_top_sql():
    return "DELETE FROM tab_polygon_geopts_binding_top WHERE ref_polygon=%s;"

def delete_bindings_bottom_sql():
    return "DELETE FROM tab_polygon_geopts_binding_bottom WHERE ref_polygon=%s;"

def insert_binding_top_sql():
    return """
        INSERT INTO tab_polygon_geopts_binding_top (ref_polygon, pts_from, pts_to)
        VALUES (%s, %s, %s)
        ON CONFLICT (ref_polygon, pts_from, pts_to) DO NOTHING;
    """

def insert_binding_bottom_sql():
    return """
        INSERT INTO tab_polygon_geopts_binding_bottom (ref_polygon, pts_from, pts_to)
        VALUES (%s, %s, %s)
        ON CONFLICT (ref_polygon, pts_from, pts_to) DO NOTHING;
    """


def select_polygons_with_bindings_sql():
    return """
        SELECT DISTINCT ref_polygon
        FROM (
          SELECT ref_polygon FROM tab_polygon_geopts_binding_top
          UNION
          SELECT ref_polygon FROM tab_polygon_geopts_binding_bottom
        ) s
        ORDER BY ref_polygon;
    """

def rebuild_geom_sql():
    """Legacy entry point; database rules protect manual geometry edits."""
    return "SELECT public.rebuild_polygon_geoms_from_geopts(%s)"


def find_geopts_srid_sql():
    """
    Returns SRID assigned to tab_geopts.pts_geom typmod (after set_project_srid).
    Casts current_schema() to text to match PostGIS Find_SRID signature.
    """
    return "SELECT Find_SRID(current_schema()::text, 'tab_geopts'::text, 'pts_geom'::text);"




def polygon_geoms_geojson_sql():
    """
    Returns (geom_top_geojson, geom_bottom_geojson) for a polygon_name.
    Geoms are transformed to EPSG:4326 and forced to 2D for Leaflet.
    Params: (polygon_name,)
    """
    return """
        SELECT
            CASE
              WHEN geom_top IS NULL THEN NULL
              ELSE ST_AsGeoJSON(ST_Force2D(ST_Transform(geom_top, 4326)))
            END AS top_gj,
            CASE
              WHEN geom_bottom IS NULL THEN NULL
              ELSE ST_AsGeoJSON(ST_Force2D(ST_Transform(geom_bottom, 4326)))
            END AS bottom_gj
        FROM tab_polygons
        WHERE polygon_name = %s;
    """


def find_polygons_srid_sql():
    """
    Returns SRID of tab_polygons geometry typmod.
    Prefer geom_top, fallback to geom_bottom.
    Casts to text to satisfy Find_SRID signature.
    """
    return """
        SELECT NULLIF(Find_SRID(current_schema()::text, 'tab_polygons'::text, 'geom_top'::text), 0) AS srid
        UNION ALL
        SELECT NULLIF(Find_SRID(current_schema()::text, 'tab_polygons'::text, 'geom_bottom'::text), 0) AS srid
        LIMIT 1;
    """



# parent a children are important when deleting polygons - children are "reparented" to grandfather
def get_polygon_parent_sql():
    """Get parent_name for polygon. Params: (polygon_name,)"""
    return """
        SELECT parent_name
        FROM tab_polygons
        WHERE polygon_name = %s;
    """

def reparent_children_sql():
    """
    Re-parent direct children of a polygon to a new parent (possibly NULL).
    Params: (new_parent_name, old_parent_name)
    """
    return """
        UPDATE tab_polygons
        SET parent_name = %s
        WHERE parent_name = %s;
    """


def delete_polygon_sql():
    """Delete polygon by name. Params: (polygon_name,)"""
    return "DELETE FROM tab_polygons WHERE polygon_name = %s;"


# -------------------------
# Shapefile export helpers
# -------------------------

def srtext_by_srid_sql():
    """
    Returns SR-Text (WKT) from spatial_ref_sys for a given SRID.
    Params: (srid,)
    """
    return "SELECT srtext FROM spatial_ref_sys WHERE srid = %s;"


def polygons_geojson_sql():
    """
    Returns (polygon_name, ST_AsGeoJSON(geom)) for all polygons with non-NULL geom.
    """
    return """
        SELECT polygon_name, ST_AsGeoJSON(geom)
        FROM tab_polygons
        WHERE geom IS NOT NULL;
    """

# -------------------------
# SQLs for media handling
# -------------------------

def insert_photo_sql():
    """
    Insert one photo metadata row.
    Params:
      (id_photo, photo_typ, datum, author, notes,
       mime_type, file_size, checksum_sha256,
       shoot_datetime, gps_lat, gps_lon, gps_alt, exif_json)
    """
    return """
        INSERT INTO tab_photos (
            id_photo, photo_typ, datum, author, notes,
            mime_type, file_size, checksum_sha256,
            shoot_datetime, gps_lat, gps_lon, gps_alt, exif_json
        )
        VALUES (
            %s, %s, %s, %s, %s,
            %s, %s, %s,
            %s, %s, %s, %s, %s
        );
    """


# -------------------------
# Polygons ↔ media helpers
# -------------------------

def polygon_exists_sql():
    """Check polygon exists by polygon_name. Params: (polygon_name,)"""
    return "SELECT 1 FROM tab_polygons WHERE polygon_name = %s;"


def link_polygon_photo_sql():
    """Params: (polygon_name, id_photo)"""
    return """
        INSERT INTO tabaid_polygon_photos (ref_polygon, ref_photo)
        VALUES (%s, %s);
    """

def link_polygon_sketch_sql():
    """Params: (polygon_name, id_sketch)"""
    return """
        INSERT INTO tabaid_polygon_sketches (ref_polygon, ref_sketch)
        VALUES (%s, %s);
    """

def link_polygon_photogram_sql():
    """Params: (polygon_name, id_photogram)"""
    return """
        INSERT INTO tabaid_polygon_photograms (ref_polygon, ref_photogram)
        VALUES (%s, %s);
    """

def polygons_geojson_top_bottom_sql():
    return """
        SELECT
            polygon_name,
            CASE WHEN geom_top IS NOT NULL
              THEN ST_AsGeoJSON(ST_Transform(ST_Force2D(geom_top), 4326))
              ELSE NULL END AS top_gj,
            CASE WHEN geom_bottom IS NOT NULL
              THEN ST_AsGeoJSON(ST_Transform(ST_Force2D(geom_bottom), 4326))
              ELSE NULL END AS bottom_gj
        FROM tab_polygons
        ORDER BY polygon_name;
    """


def polygons_hierarchy_sql():
    """Returns (polygon_name, parent_name) for hierarchy diagram."""
    return """
        SELECT polygon_name, parent_name
        FROM tab_polygons
        ORDER BY polygon_name;
    """

# ----------------------------------------------------
# Sections: SQL helpers (manual create + bindings + SU links)
# ----------------------------------------------------

def get_sections_list_sql():
    """
    Listing for /sections:
      - srid_txt: SRID inferred from geopts used by section (— / <srid> / mixed)
      - ranges_txt: e.g. "1-4, 7-9, 12-13"
      - sj_nr: count of linked SUs
      - ranges_from/ranges_to and sj_ids are used to pre-fill the edit modal
      - documented_by: linked graphic documentation ids
    """
    return """
        WITH r AS (
            SELECT
                b.ref_section::int4 AS id_section,
                STRING_AGG(CASE WHEN b.pts_from = b.pts_to THEN b.pts_from::text
                    ELSE b.pts_from::text || '-' || b.pts_to::text END,
                    ', ' ORDER BY b.pts_from, b.pts_to) AS ranges_txt,
                ARRAY_AGG(b.pts_from::int4 ORDER BY b.pts_from, b.pts_to) AS ranges_from,
                ARRAY_AGG(b.pts_to::int4 ORDER BY b.pts_from, b.pts_to) AS ranges_to
            FROM tab_section_geopts_binding b
            GROUP BY b.ref_section::int4
        ),
        sj AS (
            SELECT
                x.ref_section::int4 AS id_section,
                COUNT(*)::int AS sj_nr,
                ARRAY_AGG(x.ref_sj::int4 ORDER BY x.ref_sj::int4) AS sj_ids
            FROM tabaid_sj_section x
            GROUP BY x.ref_section::int4
        ),
        sr AS (
            SELECT
                b.ref_section::int4 AS id_section,
                CASE
                    WHEN COUNT(g.id_pts) = 0 THEN '—'
                    WHEN COUNT(DISTINCT ST_SRID(g.pts_geom)) = 1 THEN MIN(ST_SRID(g.pts_geom))::text
                    ELSE 'mixed'
                END AS srid_txt
            FROM tab_section_geopts_binding b
            LEFT JOIN tab_geopts g
              ON g.id_pts BETWEEN b.pts_from AND b.pts_to
            GROUP BY b.ref_section::int4
        )
        SELECT
            s.id_section,
            s.section_type,
            s.description,
            COALESCE(sr.srid_txt, '—') AS srid_txt,
            COALESCE(r.ranges_txt, '—') AS ranges_txt,
            COALESCE(sj.sj_nr, 0) AS sj_nr,
            COALESCE(r.ranges_from, ARRAY[]::int4[]) AS ranges_from,
            COALESCE(r.ranges_to, ARRAY[]::int4[]) AS ranges_to,
            COALESCE(sj.sj_ids, ARRAY[]::int4[]) AS sj_ids,
            jsonb_build_object(
              'photos',
                COALESCE(
                  (
                    SELECT jsonb_agg(x.ref_photo ORDER BY x.ref_photo)
                    FROM tabaid_section_photos x
                    WHERE x.ref_section = s.id_section
                  ),
                  '[]'::jsonb
                ),
              'photograms',
                COALESCE(
                  (
                    SELECT jsonb_agg(x.ref_photogram ORDER BY x.ref_photogram)
                    FROM tabaid_section_photograms x
                    WHERE x.ref_section = s.id_section
                  ),
                  '[]'::jsonb
                ),
              'drawings',
                COALESCE(
                  (
                    SELECT jsonb_agg(x.ref_drawing ORDER BY x.ref_drawing)
                    FROM tabaid_section_drawings x
                    WHERE x.ref_section = s.id_section
                  ),
                  '[]'::jsonb
                ),
              'sketches',
                COALESCE(
                  (
                    SELECT jsonb_agg(x.ref_sketch ORDER BY x.ref_sketch)
                    FROM tabaid_section_sketches x
                    WHERE x.ref_section = s.id_section
                  ),
                  '[]'::jsonb
                )
            ) AS documented_by
        FROM tab_section s
        LEFT JOIN r  ON r.id_section  = s.id_section
        LEFT JOIN sj ON sj.id_section = s.id_section
        LEFT JOIN sr ON sr.id_section = s.id_section
        ORDER BY s.id_section;
    """


def list_sj_ids_sql():
    """Simple list of SUs IDs for multi-select."""
    return "SELECT id_sj FROM tab_sj ORDER BY id_sj;"


def insert_section_manual_sql():
    """
    Create section metadata without overwriting an existing section.
    Params: (id_section, section_type, description)
    """
    return """
        INSERT INTO tab_section (id_section, section_type, description)
        VALUES (%s, %s, NULLIF(%s,''))
        ON CONFLICT (id_section)
        DO NOTHING
        RETURNING id_section;
    """


def update_section_manual_sql():
    """Edit an existing section. Params: (section_type, description, id_section)."""
    return """
        UPDATE tab_section
        SET section_type = %s, description = NULLIF(%s, '')
        WHERE id_section = %s
        RETURNING id_section;
    """


def delete_section_geopts_bindings_sql():
    """Params: (id_section,)"""
    return "DELETE FROM tab_section_geopts_binding WHERE ref_section = %s;"


def insert_section_geopts_binding_sql():
    """Params: (id_section, pts_from, pts_to)"""
    return """
        INSERT INTO tab_section_geopts_binding (ref_section, pts_from, pts_to)
        VALUES (%s, %s, %s)
        ON CONFLICT (ref_section, pts_from, pts_to) DO NOTHING;
    """


def spatial_section_import_sql():
    """Replace the line recipe, preserving geometry until a confirmed build succeeds."""
    return """INSERT INTO tab_entity_geometries
        (ref_section,geometry_role,is_proxy,build_method,build_geometry_type)
        VALUES (%s,'section_trace',false,'ordered_line','LineString')
        ON CONFLICT (ref_section) WHERE ref_section IS NOT NULL
        DO UPDATE SET build_method=EXCLUDED.build_method,
            build_geometry_type=EXCLUDED.build_geometry_type,legacy_point_ranges=NULL
        RETURNING id_geometry"""


def delete_section_sj_links_sql():
    """Delete M:N links SECTION→SU. Params: (id_section,)"""
    return "DELETE FROM tabaid_sj_section WHERE ref_section = %s;"


def insert_section_sj_link_sql():
    """
    Insert one SECTION↔SU link.
    Params: (ref_sj, ref_section)
    Tip: if you add UNIQUE(ref_sj, ref_section), you can safely DO NOTHING on conflict.
    """
    return """
        INSERT INTO tabaid_sj_section (ref_sj, ref_section)
        VALUES (%s, %s)
        ON CONFLICT DO NOTHING;
    """


def section_exists_sql():
    """Check section exists. Params: (id_section,)"""
    return "SELECT 1 FROM tab_section WHERE id_section = %s;"


def list_su_section_choices_sql():
    return "SELECT id_section, section_type, description FROM tab_section ORDER BY id_section;"


# -------------------------
# Sections ↔ media helpers
# -------------------------

def link_section_photo_sql():
    """Params: (id_section, id_photo)"""
    return """
        INSERT INTO tabaid_section_photos (ref_section, ref_photo)
        VALUES (%s, %s);
    """

def link_section_sketch_sql():
    """Params: (id_section, id_sketch)"""
    return """
        INSERT INTO tabaid_section_sketches (ref_section, ref_sketch)
        VALUES (%s, %s);
    """

def link_section_photogram_sql():
    """Params: (id_section, id_photogram)"""
    return """
        INSERT INTO tabaid_section_photograms (ref_section, ref_photogram)
        VALUES (%s, %s);
    """

def link_section_drawing_sql():
    """Params: (id_section, id_drawing)"""
    return """
        INSERT INTO tabaid_section_drawings (ref_section, ref_drawing)
        VALUES (%s, %s);
    """

def select_sections_with_bindings_sql():
    """
    Returns section IDs that have at least one binding row.
    """
    return """
        SELECT DISTINCT ref_section::int4
        FROM tab_section_geopts_binding
        ORDER BY ref_section::int4;
    """


def section_line_geojson_by_id_sql():
    """Read the saved section representation, including edits from GIS."""
    return "SELECT ST_AsGeoJSON(geom) FROM tab_entity_geometries WHERE ref_section=%s"


def sections_lines_geojson_sql():
    """Read the saved section representation, including edits from GIS."""
    return "SELECT ref_section,ST_AsGeoJSON(geom) FROM tab_entity_geometries WHERE ref_section IS NOT NULL AND geom IS NOT NULL ORDER BY ref_section"


def sections_lines_geojson_4326_sql():
    """Read the saved section representation, including edits from GIS."""
    return "SELECT ref_section,ST_AsGeoJSON(ST_Transform(geom,4326)) FROM tab_entity_geometries WHERE ref_section IS NOT NULL AND geom IS NOT NULL AND ST_SRID(geom)>0 ORDER BY ref_section"


def upsert_geopt_sql():
    """
    Upsert into tab_geopts with XY transformed from source_epsg -> target_srid.
    Params: (x_src, y_src, h_src, source_epsg, target_srid, id_pts, h_src, code, code, code, notes)
    Note: Z (h) is stored as provided (no vertical transform).
    """
    return """
        WITH p AS (
            SELECT ST_Transform(
                       ST_SetSRID(ST_MakePoint(%s, %s, %s), %s),
                       %s
                   ) AS g
        )
        INSERT INTO tab_geopts (id_pts, x, y, h, code, notes)
        SELECT
            %s,
            ST_X(p.g),
            ST_Y(p.g),
            %s,
            CASE
              WHEN NULLIF(BTRIM(%s), '') IS NULL THEN NULL
              WHEN UPPER(BTRIM(%s)) IN ('SU','FX','EP','FO','NI','PF','FI','PR','SP')
                THEN UPPER(BTRIM(%s))::geopt_code
              ELSE NULL
            END,
            NULLIF(BTRIM(%s), '')
        FROM p
        ON CONFLICT (id_pts) DO UPDATE SET
            x    = EXCLUDED.x,
            y    = EXCLUDED.y,
            h    = EXCLUDED.h,
            code = EXCLUDED.code,
            notes = COALESCE(EXCLUDED.notes, tab_geopts.notes);
    """


#############################
## Geodesy queries
#############################

def list_geopts_sql():
    """
    List points (for modal table).
    Params: (q, q_like, q_like, id_from, id_from, id_to, id_to, limit, offset)
    """
    return """
      SELECT id_pts, x, y, h, code::text AS code, notes
      FROM tab_geopts
      WHERE
        (
          %s IS NULL
          OR code::text ILIKE %s
          OR notes ILIKE %s
        )
        AND (%s IS NULL OR id_pts >= %s)
        AND (%s IS NULL OR id_pts <= %s)
      ORDER BY id_pts
      LIMIT %s OFFSET %s;
    """


def export_geopts_sql():
    """Export every point matching the modal filters."""
    return """
      SELECT id_pts, x, y, h, code::text AS code, notes
      FROM tab_geopts
      WHERE
        (
          %s IS NULL
          OR code::text ILIKE %s
          OR notes ILIKE %s
        )
        AND (%s IS NULL OR id_pts >= %s)
        AND (%s IS NULL OR id_pts <= %s)
      ORDER BY id_pts;
    """


def count_geopts_sql():
    """Count points matching the modal filters."""
    return """
      SELECT COUNT(*)::int
      FROM tab_geopts
      WHERE
        (
          %s IS NULL
          OR code::text ILIKE %s
          OR notes ILIKE %s
        )
        AND (%s IS NULL OR id_pts >= %s)
        AND (%s IS NULL OR id_pts <= %s);
    """


def geopts_overview_sql():
    """Return total point count and highest point ID."""
    return """
      SELECT COUNT(*)::int, MAX(id_pts)::int
      FROM tab_geopts;
    """


def delete_geopt_sql():
    return "DELETE FROM tab_geopts WHERE id_pts = %s;"


def update_geopt_sql():
    """
    Update x,y,h,code,notes. Trigger will maintain pts_geom.
    Params: (x, y, h, code, code, code, notes, id_pts)
    """
    return """
      UPDATE tab_geopts
      SET
        x = %s,
        y = %s,
        h = %s,
        code = CASE
                 WHEN NULLIF(BTRIM(%s), '') IS NULL THEN NULL
                 WHEN UPPER(BTRIM(%s)) IN ('SU','FX','EP','FO','NI','PF','FI','PR','SP')
                   THEN UPPER(BTRIM(%s))::geopt_code
                 ELSE NULL
               END,
        notes = NULLIF(%s, '')
      WHERE id_pts = %s;
    """


def geojson_geopts_bbox_sql():
    """
    Returns FeatureCollection of points inside bbox (bbox in EPSG:4326).
    Params: (minx, miny, maxx, maxy, target_srid, code_filter, q_like, q_like, id_from, id_to, limit)
    """
    return """
      WITH
      bbox AS (
        SELECT ST_Transform(
                 ST_MakeEnvelope(%s, %s, %s, %s, 4326),
                 %s
               ) AS g
      ),
      pts AS (
        SELECT
          g.id_pts,
          g.code::text AS code,
          g.notes,
          ST_Transform(g.pts_geom, 4326) AS geom_4326
        FROM tab_geopts g, bbox b
        WHERE g.pts_geom IS NOT NULL
          AND ST_Intersects(g.pts_geom, b.g)
          AND (%s IS NULL OR g.code::text = %s)
          AND (
            %s IS NULL
            OR g.notes ILIKE %s
            OR g.code::text ILIKE %s
          )
          AND (%s IS NULL OR g.id_pts >= %s)
          AND (%s IS NULL OR g.id_pts <= %s)
        ORDER BY g.id_pts
        LIMIT %s
      )
      SELECT json_build_object(
        'type', 'FeatureCollection',
        'features', COALESCE(json_agg(
          json_build_object(
            'type', 'Feature',
            'geometry', ST_AsGeoJSON(geom_4326)::json,
            'properties', json_build_object(
              'id_pts', id_pts,
              'code', code,
              'notes', notes
            )
          )
        ), '[]'::json)
      )
      FROM pts;
    """


def geojson_polygons_bbox_sql():
    """
    Overlay polygons (geom_top) inside bbox (bbox in EPSG:4326).
    Params: (minx, miny, maxx, maxy, target_srid, limit)
    """
    return """
      WITH
      bbox AS (
        SELECT ST_Transform(
                 ST_MakeEnvelope(%s, %s, %s, %s, 4326),
                 %s
               ) AS g
      ),
      polys AS (
        SELECT
          p.polygon_name,
          ST_Transform(p.geom_top, 4326) AS geom_4326
        FROM tab_polygons p, bbox b
        WHERE p.geom_top IS NOT NULL
          AND ST_Intersects(p.geom_top, b.g)
        ORDER BY p.polygon_name
        LIMIT %s
      )
      SELECT json_build_object(
        'type', 'FeatureCollection',
        'features', COALESCE(json_agg(
          json_build_object(
            'type', 'Feature',
            'geometry', ST_AsGeoJSON(geom_4326)::json,
            'properties', json_build_object('polygon_name', polygon_name)
          )
        ), '[]'::json)
      )
      FROM polys;
    """


def geojson_photos_bbox_sql():
    """
    Photo centroids from tab_photos (gps_lon, gps_lat, gps_alt). Assumed WGS84.
    Params: (minx, miny, maxx, maxy, limit)
    """
    return """
      WITH
      bbox AS (
        SELECT ST_MakeEnvelope(%s, %s, %s, %s, 4326) AS g
      ),
      ph AS (
        SELECT
          id_foto,
          file_name,
          gps_lat,
          gps_lon,
          gps_alt,
          ST_SetSRID(ST_MakePoint(gps_lon, gps_lat, COALESCE(gps_alt, 0)), 4326) AS geom_4326
        FROM tab_photos
        WHERE gps_lat IS NOT NULL AND gps_lon IS NOT NULL
        LIMIT %s
      ),
      inside AS (
        SELECT *
        FROM ph, bbox
        WHERE ST_Intersects(ph.geom_4326, bbox.g)
      )
      SELECT json_build_object(
        'type', 'FeatureCollection',
        'features', COALESCE(json_agg(
          json_build_object(
            'type', 'Feature',
            'geometry', ST_AsGeoJSON(geom_4326)::json,
            'properties', json_build_object(
              'id_foto', id_foto,
              'file_name', file_name,
              'gps_alt', gps_alt
            )
          )
        ), '[]'::json)
      )
      FROM inside;
    """

# this query serves for getting extent of geodesy points - then used for scaling map automatically
def geopts_extent_4326_sql():
    """
    Returns bbox of tab_geopts points in EPSG:4326.
    Output: (minx, miny, maxx, maxy) or all NULL if no points.
    """
    return """
      WITH e AS (
        SELECT ST_Extent(ST_Transform(pts_geom, 4326)) AS ext
        FROM tab_geopts
        WHERE pts_geom IS NOT NULL
      )
      SELECT
        ST_XMin(ext), ST_YMin(ext), ST_XMax(ext), ST_YMax(ext)
      FROM e;
    """

# -------------------------
# Structure attribute glossaries
# -------------------------

STRUCTURE_GLOSSARIES = {
    "structure_typ": ("gloss_structure_type", 80),
    "construction_typ": ("gloss_construction_type", 100),
    "binder": ("gloss_binder", 60),
    "basic_material": ("gloss_basic_material", 60),
}


def list_structure_glossary_sql(field):
    """Only fixed identifiers from STRUCTURE_GLOSSARIES may enter this SQL."""
    table, _ = STRUCTURE_GLOSSARIES[field]
    return f"SELECT type_code FROM public.{table} WHERE is_active IS TRUE ORDER BY sort_order, type_code;"


def insert_structure_glossary_sql(field):
    """Params: (type_code,). Defining an inactive entry reactivates it."""
    table, _ = STRUCTURE_GLOSSARIES[field]
    return f"""
        INSERT INTO public.{table} (type_code) VALUES (%s)
        ON CONFLICT (type_code) DO UPDATE SET is_active = true
        RETURNING type_code;
    """


# -------------------------
# Finds & Samples (glossaries + CRUD + linking)
# -------------------------

def list_find_types_sql():
    """Return active find types for dropdown. No params."""
    return """
        SELECT type_code
        FROM gloss_find_type
        WHERE is_active IS TRUE
        ORDER BY sort_order, type_code;
    """


def insert_find_type_sql():
    """Params: (type_code,)"""
    return """
        INSERT INTO gloss_find_type (type_code)
        VALUES (LOWER(BTRIM(%s)))
        ON CONFLICT (type_code) DO NOTHING;
    """


def list_sample_types_sql():
    """Return active sample types for dropdown. No params."""
    return """
        SELECT type_code
        FROM gloss_sample_type
        WHERE is_active IS TRUE
        ORDER BY sort_order, type_code;
    """


def insert_sample_type_sql():
    """Params: (type_code,)"""
    return """
        INSERT INTO gloss_sample_type (type_code)
        VALUES (LOWER(BTRIM(%s)))
        ON CONFLICT (type_code) DO NOTHING;
    """


def list_polygons_names_sql():
    """Return polygon names for dropdown. No params."""
    return """
        SELECT polygon_name
        FROM tab_polygons
        ORDER BY polygon_name;
    """


def find_exists_sql():
    """Params: (id_find,)"""
    return "SELECT 1 FROM tab_finds WHERE id_find = %s;"


def sample_exists_sql():
    """Params: (id_sample,)"""
    return "SELECT 1 FROM tab_samples WHERE id_sample = %s;"


def insert_find_sql():
    """
    Params:
      (id_find, ref_find_type, description, count, ref_sj, ref_geopt, ref_polygon, box)
    """
    return """
        INSERT INTO tab_finds (
            id_find, ref_find_type, description, count, ref_sj, ref_geopt, ref_polygon, box
        )
        VALUES (%s, %s, NULLIF(%s,''), %s, %s, %s, NULLIF(%s,''), %s);
    """


def update_find_sql():
    """
    Params:
      (ref_find_type, description, count, ref_sj, ref_geopt, ref_polygon, box, id_find)
    """
    return """
        UPDATE tab_finds SET
          ref_find_type = %s,
          description   = NULLIF(%s,''),
          count         = %s,
          ref_sj        = %s,
          ref_geopt     = COALESCE(%s, ref_geopt),
          ref_polygon   = NULLIF(%s,''),
          box           = %s
        WHERE id_find = %s;
    """


def delete_find_sql():
    """Params: (id_find,)"""
    return "DELETE FROM tab_finds WHERE id_find = %s;"


def list_finds_sql():
    """Params: (limit, offset)"""
    return """
        SELECT
          id_find, ref_find_type, ref_sj, count, box,
          ref_polygon, ref_geopt,
          COALESCE(description,'') AS description
        FROM tab_finds
        ORDER BY id_find DESC
        LIMIT %s OFFSET %s;
    """


def count_finds_sql():
    """Return total finds count."""
    return "SELECT COUNT(*)::int FROM tab_finds;"


def get_find_sql():
    """Params: (id_find,)"""
    return """
        SELECT
          id_find, ref_find_type, ref_sj, count, box,
          ref_polygon, ref_geopt,
          COALESCE(description,'') AS description
        FROM tab_finds
        WHERE id_find = %s;
    """


def insert_sample_sql():
    """
    Params:
      (id_sample, ref_sample_type, description, ref_sj, ref_geopt, ref_polygon)
    """
    return """
        INSERT INTO tab_samples (
            id_sample, ref_sample_type, description, ref_sj, ref_geopt, ref_polygon
        )
        VALUES (%s, %s, NULLIF(%s,''), %s, %s, NULLIF(%s,''));
    """


def update_sample_sql():
    """
    Params:
      (ref_sample_type, description, ref_sj, ref_geopt, ref_polygon, id_sample)
    """
    return """
        UPDATE tab_samples SET
          ref_sample_type = %s,
          description     = NULLIF(%s,''),
          ref_sj          = %s,
          ref_geopt       = COALESCE(%s, ref_geopt),
          ref_polygon     = NULLIF(%s,'')
        WHERE id_sample = %s;
    """


def delete_sample_sql():
    """Params: (id_sample,)"""
    return "DELETE FROM tab_samples WHERE id_sample = %s;"


def list_samples_sql():
    """Params: (limit, offset)"""
    return """
        SELECT
          id_sample, ref_sample_type, ref_sj,
          ref_polygon, ref_geopt,
          COALESCE(description,'') AS description
        FROM tab_samples
        ORDER BY id_sample DESC
        LIMIT %s OFFSET %s;
    """


def count_samples_sql():
    """Return total samples count."""
    return "SELECT COUNT(*)::int FROM tab_samples;"


def get_sample_sql():
    """Params: (id_sample,)"""
    return """
        SELECT
          id_sample, ref_sample_type, ref_sj,
          ref_polygon, ref_geopt,
          COALESCE(description,'') AS description
        FROM tab_samples
        WHERE id_sample = %s;
    """



# -------------------------
# Finds & Samples: link media
# -------------------------

def link_find_photo_sql():
    """Idempotent link. Params: (id_find, id_photo, id_find, id_photo)"""
    return """
        INSERT INTO tabaid_finds_photos (ref_find, ref_photo)
        SELECT %s, %s
        WHERE NOT EXISTS (
          SELECT 1 FROM tabaid_finds_photos
          WHERE ref_find = %s AND ref_photo = %s
        );
    """


def link_find_sketch_sql():
    """Idempotent link. Params: (id_find, id_sketch, id_find, id_sketch)"""
    return """
        INSERT INTO tabaid_finds_sketches (ref_find, ref_sketch)
        SELECT %s, %s
        WHERE NOT EXISTS (
          SELECT 1 FROM tabaid_finds_sketches
          WHERE ref_find = %s AND ref_sketch = %s
        );
    """


def link_sample_photo_sql():
    """Idempotent link. Params: (id_sample, id_photo, id_sample, id_photo)"""
    return """
        INSERT INTO tabaid_samples_photos (ref_sample, ref_photo)
        SELECT %s, %s
        WHERE NOT EXISTS (
          SELECT 1 FROM tabaid_samples_photos
          WHERE ref_sample = %s AND ref_photo = %s
        );
    """


def link_sample_sketch_sql():
    """Idempotent link. Params: (id_sample, id_sketch, id_sample, id_sketch)"""
    return """
        INSERT INTO tabaid_samples_sketches (ref_sample, ref_sketch)
        SELECT %s, %s
        WHERE NOT EXISTS (
          SELECT 1 FROM tabaid_samples_sketches
          WHERE ref_sample = %s AND ref_sketch = %s
        );
    """



# -------------------------
# SQLs for MEDIA/PHOTO handling (helpers for photos route)
# -------------------------

def photo_exists_sql():
    return "SELECT 1 FROM tab_photos WHERE id_photo = %s LIMIT 1;"


def checksum_exists_sql():
    return "SELECT 1 FROM tab_photos WHERE checksum_sha256 = %s LIMIT 1;"


def update_photo_sql():
    """
    Params: (photo_typ, datum, author, notes, id_photo)
    """
    return """
        UPDATE tab_photos
           SET photo_typ = %s,
               datum = %s,
               author = %s,
               notes = %s
         WHERE id_photo = %s;
    """


def delete_photo_sql():
    return "DELETE FROM tab_photos WHERE id_photo = %s;"


def get_photo_sql():
    return """
        SELECT
            id_photo, photo_typ, datum, author, notes,
            mime_type, file_size, checksum_sha256,
            shoot_datetime, gps_lat, gps_lon, gps_alt
        FROM tab_photos
        WHERE id_photo = %s;
    """


def list_photos_sql(where_sql: str = "", order_sql: str = "", limit_sql: str = ""):
    base = """
        SELECT
            p.id_photo, p.photo_typ, p.datum, p.author, p.notes,
            p.mime_type, p.file_size, p.checksum_sha256,
            p.shoot_datetime, p.gps_lat, p.gps_lon, p.gps_alt,
            (SELECT COUNT(*) FROM tabaid_photo_sj l WHERE l.ref_photo = p.id_photo) AS sj_count,
            (SELECT COUNT(*) FROM tabaid_polygon_photos l WHERE l.ref_photo = p.id_photo) AS polygon_count,
            (SELECT COUNT(*) FROM tabaid_section_photos l WHERE l.ref_photo = p.id_photo) AS section_count,
            (SELECT COUNT(*) FROM tabaid_finds_photos l WHERE l.ref_photo = p.id_photo) AS find_count,
            (SELECT COUNT(*) FROM tabaid_samples_photos l WHERE l.ref_photo = p.id_photo) AS sample_count,
            ARRAY(SELECT l.ref_sj FROM tabaid_photo_sj l WHERE l.ref_photo = p.id_photo ORDER BY l.ref_sj) AS sj_ids,
            ARRAY(SELECT l.ref_polygon FROM tabaid_polygon_photos l WHERE l.ref_photo = p.id_photo ORDER BY l.ref_polygon) AS polygon_names,
            ARRAY(SELECT l.ref_section FROM tabaid_section_photos l WHERE l.ref_photo = p.id_photo ORDER BY l.ref_section) AS section_ids,
            ARRAY(SELECT l.ref_find FROM tabaid_finds_photos l WHERE l.ref_photo = p.id_photo ORDER BY l.ref_find) AS find_ids,
            ARRAY(SELECT l.ref_sample FROM tabaid_samples_photos l WHERE l.ref_photo = p.id_photo ORDER BY l.ref_sample) AS sample_ids
        FROM tab_photos p
    """
    return base + "\n" + (where_sql or "") + "\n" + (order_sql or "") + "\n" + (limit_sql or "") + ";"


def count_photos_sql(where_sql: str = ""):
    return "SELECT COUNT(*) FROM tab_photos p " + (where_sql or "") + ";"


def stats_basic_sql():
    return "SELECT COUNT(*)::bigint, COALESCE(SUM(file_size),0)::bigint FROM tab_photos;"


def stats_by_type_sql():
    return """
        SELECT photo_typ, COUNT(*)::bigint
        FROM tab_photos
        GROUP BY photo_typ
        ORDER BY COUNT(*) DESC, photo_typ;
    """


# -------------------------
# Search endpoints (AJAX for select2 in media handling)
# -------------------------


# -------------------------
# SQLs for photograms handling
# -------------------------

def personalia_exists_sql():
    return "SELECT 1 FROM gloss_personalia WHERE mail=%s LIMIT 1;"


def insert_photogram_sql():
    return """
        INSERT INTO tab_photograms (
            id_photogram, photogram_typ, datum, ref_sketch, notes,
            mime_type, file_size, checksum_sha256,
            ref_photo_from, ref_photo_to, author
        )
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s);
    """

def update_photogram_sql():
    return """
        UPDATE tab_photograms
        SET photogram_typ=%s,
            datum=%s,
            ref_sketch=%s,
            notes=%s,
            mime_type=%s,
            file_size=%s,
            checksum_sha256=%s,
            ref_photo_from=%s,
            ref_photo_to=%s,
            author=%s
        WHERE id_photogram=%s;
    """

def delete_photogram_sql():
    return "DELETE FROM tab_photograms WHERE id_photogram=%s;"

def photogram_checksum_exists_sql():
    return "SELECT 1 FROM tab_photograms WHERE checksum_sha256=%s LIMIT 1;"

def photogram_exists_sql():
    return "SELECT 1 FROM tab_photograms WHERE id_photogram=%s LIMIT 1;"


# --- link tables (SU / polygon / section) ---
def link_photogram_sj_sql():
    return """
        INSERT INTO tabaid_photogram_sj (ref_photogram, ref_sj)
        VALUES (%s, %s)
        ON CONFLICT DO NOTHING;
    """

def unlink_photogram_sj_sql():
    return "DELETE FROM tabaid_photogram_sj WHERE ref_photogram=%s AND ref_sj=%s;"

def link_photogram_polygon_sql():
    return """
        INSERT INTO tabaid_polygon_photograms (ref_polygon, ref_photogram)
        VALUES (%s, %s)
        ON CONFLICT DO NOTHING;
    """

def unlink_photogram_polygon_sql():
    return "DELETE FROM tabaid_polygon_photograms WHERE ref_polygon=%s AND ref_photogram=%s;"

def link_photogram_section_sql():
    return """
        INSERT INTO tabaid_section_photograms (ref_section, ref_photogram)
        VALUES (%s, %s)
        ON CONFLICT DO NOTHING;
    """

def unlink_photogram_section_sql():
    return "DELETE FROM tabaid_section_photograms WHERE ref_section=%s AND ref_photogram=%s;"


# --- geopts ranges ---
def insert_photogram_geopts_range_sql():
    return """
        INSERT INTO tabaid_photogram_geopts (ref_photogram, ref_geopt_from, ref_geopt_to)
        VALUES (%s, %s, %s)
        ON CONFLICT DO NOTHING;
    """

def delete_photogram_geopts_ranges_sql():
    return "DELETE FROM tabaid_photogram_geopts WHERE ref_photogram=%s;"

def select_photogram_geopts_ranges_sql():
    return """
        SELECT ref_geopt_from, ref_geopt_to
        FROM tabaid_photogram_geopts
        WHERE ref_photogram=%s
        ORDER BY ref_geopt_from, ref_geopt_to;
    """


# --- list / detail / links / stats ---
def select_photograms_page_sql(
    *,
    orphan_only: bool,
    has_typ: bool,
    has_sketch: bool,
    has_pf: bool,
    has_pt: bool,
    has_sj: bool,
    has_polygon: bool,
    has_section: bool,
):
    """
    Page select for photograms with optional filters.
    Params dict:
      typ_list, ref_sketch, ref_photo_from, ref_photo_to,
      sj_ids, polygon_names, section_ids,
      limit, offset
    """
    where = ["1=1"]

    if orphan_only:
        where.append("""
          NOT EXISTS (SELECT 1 FROM tabaid_photogram_sj s WHERE s.ref_photogram=p.id_photogram)
          AND NOT EXISTS (SELECT 1 FROM tabaid_polygon_photograms pp WHERE pp.ref_photogram=p.id_photogram)
          AND NOT EXISTS (SELECT 1 FROM tabaid_section_photograms sp WHERE sp.ref_photogram=p.id_photogram)
          AND NOT EXISTS (SELECT 1 FROM tabaid_photogram_geopts g WHERE g.ref_photogram=p.id_photogram)
        """)

    if has_typ:
        where.append("p.photogram_typ = ANY(%(typ_list)s)")
    if has_sketch:
        where.append("p.ref_sketch = %(ref_sketch)s")
    if has_pf:
        where.append("p.ref_photo_from = %(ref_photo_from)s")
    if has_pt:
        where.append("p.ref_photo_to = %(ref_photo_to)s")

    # --- entity filters ---
    if has_sj:
        where.append("""
          EXISTS (
            SELECT 1
            FROM tabaid_photogram_sj x
            WHERE x.ref_photogram = p.id_photogram
              AND x.ref_sj = ANY(%(sj_ids)s)
          )
        """)

    if has_polygon:
        where.append("""
          EXISTS (
            SELECT 1
            FROM tabaid_polygon_photograms x
            WHERE x.ref_photogram = p.id_photogram
              AND x.ref_polygon = ANY(%(polygon_names)s)
          )
        """)

    if has_section:
        where.append("""
          EXISTS (
            SELECT 1
            FROM tabaid_section_photograms x
            WHERE x.ref_photogram = p.id_photogram
              AND x.ref_section = ANY(%(section_ids)s)
          )
        """)

    where_sql = " AND ".join(f"({w})" for w in where)

    return f"""
      SELECT
        p.id_photogram,
        p.photogram_typ,
        p.datum,
        p.ref_sketch,
        p.notes,
        p.ref_photo_from,
        p.ref_photo_to,
        json_build_object(
          'sj',      (SELECT COUNT(*) FROM tabaid_photogram_sj s WHERE s.ref_photogram=p.id_photogram),
          'polygon', (SELECT COUNT(*) FROM tabaid_polygon_photograms pp WHERE pp.ref_photogram=p.id_photogram),
          'section', (SELECT COUNT(*) FROM tabaid_section_photograms sp WHERE sp.ref_photogram=p.id_photogram),
          'ranges',  (SELECT COUNT(*) FROM tabaid_photogram_geopts g WHERE g.ref_photogram=p.id_photogram),
          'sj_ids',
            COALESCE(
              (SELECT json_agg(s.ref_sj ORDER BY s.ref_sj)
               FROM tabaid_photogram_sj s
               WHERE s.ref_photogram=p.id_photogram),
              '[]'::json
            ),
          'polygon_names',
            COALESCE(
              (SELECT json_agg(pp.ref_polygon ORDER BY pp.ref_polygon)
               FROM tabaid_polygon_photograms pp
               WHERE pp.ref_photogram=p.id_photogram),
              '[]'::json
            ),
          'section_ids',
            COALESCE(
              (SELECT json_agg(sp.ref_section ORDER BY sp.ref_section)
               FROM tabaid_section_photograms sp
               WHERE sp.ref_photogram=p.id_photogram),
              '[]'::json
            ),
          'geopt_ranges',
            COALESCE(
              (SELECT json_agg((g.ref_geopt_from::text || '-' || g.ref_geopt_to::text)
                               ORDER BY g.ref_geopt_from, g.ref_geopt_to)
               FROM tabaid_photogram_geopts g
               WHERE g.ref_photogram=p.id_photogram),
              '[]'::json
            )
        ) AS link_counts,
        p.author
      FROM tab_photograms p
      WHERE {where_sql}
      ORDER BY p.id_photogram DESC
      LIMIT %(limit)s OFFSET %(offset)s;
    """


def select_photogram_detail_sql():
    return """
      SELECT id_photogram, photogram_typ, datum, ref_sketch, notes, ref_photo_from, ref_photo_to, author
      FROM tab_photograms
      WHERE id_photogram=%s;
    """

def select_photogram_links_sql():
    return """
      SELECT
        ARRAY(SELECT ref_sj      FROM tabaid_photogram_sj       WHERE ref_photogram=%s ORDER BY ref_sj),
        ARRAY(SELECT ref_polygon FROM tabaid_polygon_photograms WHERE ref_photogram=%s ORDER BY ref_polygon),
        ARRAY(SELECT ref_section FROM tabaid_section_photograms WHERE ref_photogram=%s ORDER BY ref_section);
    """

def photograms_stats_sql():
    return """
      SELECT
        (SELECT COUNT(*) FROM tab_photograms) AS total_cnt,
        (SELECT COALESCE(SUM(file_size),0) FROM tab_photograms) AS total_bytes,
        (SELECT COUNT(*) FROM tab_photograms p
          WHERE
            NOT EXISTS (SELECT 1 FROM tabaid_photogram_sj s WHERE s.ref_photogram=p.id_photogram)
            AND NOT EXISTS (SELECT 1 FROM tabaid_polygon_photograms pp WHERE pp.ref_photogram=p.id_photogram)
            AND NOT EXISTS (SELECT 1 FROM tabaid_section_photograms sp WHERE sp.ref_photogram=p.id_photogram)
            AND NOT EXISTS (SELECT 1 FROM tabaid_photogram_geopts g WHERE g.ref_photogram=p.id_photogram)
        ) AS orphan_cnt;
    """

def photograms_stats_by_type_sql():
    return """
      SELECT photogram_typ, COUNT(*)
      FROM tab_photograms
      GROUP BY photogram_typ
      ORDER BY COUNT(*) DESC, photogram_typ;
    """


# --- search SQLs (SearchSelect) ---
def search_sj_sql():
    return """
      SELECT id_sj::text AS id, ('SU ' || id_sj::text) AS text
      FROM tab_sj
      WHERE id_sj::text ILIKE %s
      ORDER BY id_sj
      LIMIT %s OFFSET %s;
    """

def search_polygons_sql():
    return """
      SELECT polygon_name AS id, polygon_name AS text
      FROM tab_polygons
      WHERE polygon_name ILIKE %s
      ORDER BY polygon_name
      LIMIT %s OFFSET %s;
    """

def search_sections_sql():
    return """
      SELECT id_section::text AS id, ('Section ' || id_section::text) AS text
      FROM tab_section
      WHERE id_section::text ILIKE %s
      ORDER BY id_section
      LIMIT %s OFFSET %s;
    """

def search_sketches_sql():
    return """
      SELECT id_sketch AS id, id_sketch AS text
      FROM tab_sketches
      WHERE id_sketch ILIKE %s
      ORDER BY id_sketch
      LIMIT %s OFFSET %s;
    """

def search_photos_sql():
    return """
      SELECT id_photo AS id, id_photo AS text
      FROM tab_photos
      WHERE id_photo ILIKE %s
      ORDER BY id_photo DESC
      LIMIT %s OFFSET %s;
    """


# -------------------------
# SQLs for sketches handling
# -------------------------

def insert_sketch_sql():
    return """
        INSERT INTO tab_sketches (
            id_sketch, sketch_typ, author, datum, notes,
            mime_type, file_size, checksum_sha256
        )
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s);
    """

def update_sketch_sql():
    return """
        UPDATE tab_sketches
        SET sketch_typ=%s,
            author=%s,
            datum=%s,
            notes=%s,
            mime_type=%s,
            file_size=%s,
            checksum_sha256=%s
        WHERE id_sketch=%s;
    """

def delete_sketch_sql():
    return "DELETE FROM tab_sketches WHERE id_sketch=%s;"

def sketch_exists_sql():
    return "SELECT 1 FROM tab_sketches WHERE id_sketch=%s LIMIT 1;"

def sketch_checksum_exists_sql():
    return "SELECT 1 FROM tab_sketches WHERE checksum_sha256=%s LIMIT 1;"


# --- link tables ---
def link_sketch_sj_sql():
    return """
      INSERT INTO tabaid_sj_sketch (ref_sj, ref_sketch)
      VALUES (%s, %s)
      ON CONFLICT DO NOTHING;
    """

def unlink_sketch_sj_sql():
    return "DELETE FROM tabaid_sj_sketch WHERE ref_sj=%s AND ref_sketch=%s;"

def link_sketch_polygon_sql():
    return """
      INSERT INTO tabaid_polygon_sketches (ref_polygon, ref_sketch)
      VALUES (%s, %s)
      ON CONFLICT DO NOTHING;
    """

def unlink_sketch_polygon_sql():
    return "DELETE FROM tabaid_polygon_sketches WHERE ref_polygon=%s AND ref_sketch=%s;"

def link_sketch_section_sql():
    return """
      INSERT INTO tabaid_section_sketches (ref_section, ref_sketch)
      VALUES (%s, %s)
      ON CONFLICT DO NOTHING;
    """

def unlink_sketch_section_sql():
    return "DELETE FROM tabaid_section_sketches WHERE ref_section=%s AND ref_sketch=%s;"

def link_sketch_find_sql():
    return """
      INSERT INTO tabaid_finds_sketches (ref_find, ref_sketch)
      VALUES (%s, %s)
      ON CONFLICT DO NOTHING;
    """

def unlink_sketch_find_sql():
    return "DELETE FROM tabaid_finds_sketches WHERE ref_find=%s AND ref_sketch=%s;"

def link_sketch_sample_sql():
    return """
      INSERT INTO tabaid_samples_sketches (ref_sample, ref_sketch)
      VALUES (%s, %s)
      ON CONFLICT DO NOTHING;
    """

def unlink_sketch_sample_sql():
    return "DELETE FROM tabaid_samples_sketches WHERE ref_sample=%s AND ref_sketch=%s;"


# --- SKETCHES: page query with optional filters incl. entity links ---
def select_sketches_page_sql(
    *,
    orphan_only: bool,
    has_typ: bool,
    has_author: bool,
    has_df: bool,
    has_dt: bool,
    has_sj: bool,
    has_polygon: bool,
    has_section: bool,
    has_find: bool,
    has_sample: bool,
) -> str:
    """
    Returns:
      (id_sketch, sketch_typ, author, datum, notes, link_counts_json)
    Params dict:
      typ_list, author, date_from, date_to,
      sj_list, polygon_list, section_list, find_list, sample_list,
      limit, offset
    """
    where = ["1=1"]

    if has_typ:
        where.append("s.sketch_typ = ANY(%(typ_list)s)")
    if has_author:
        where.append("s.author = %(author)s")
    if has_df:
        where.append("s.datum >= %(date_from)s")
    if has_dt:
        where.append("s.datum <= %(date_to)s")

    if has_sj:
        where.append("""
          EXISTS (
            SELECT 1
            FROM tabaid_sj_sketch x
            WHERE x.ref_sketch = s.id_sketch
              AND x.ref_sj = ANY(%(sj_list)s)
          )
        """)

    if has_polygon:
        where.append("""
          EXISTS (
            SELECT 1
            FROM tabaid_polygon_sketches x
            WHERE x.ref_sketch = s.id_sketch
              AND x.ref_polygon = ANY(%(polygon_list)s)
          )
        """)

    if has_section:
        where.append("""
          EXISTS (
            SELECT 1
            FROM tabaid_section_sketches x
            WHERE x.ref_sketch = s.id_sketch
              AND x.ref_section = ANY(%(section_list)s)
          )
        """)

    if has_find:
        where.append("""
          EXISTS (
            SELECT 1
            FROM tabaid_finds_sketches x
            WHERE x.ref_sketch = s.id_sketch
              AND x.ref_find = ANY(%(find_list)s)
          )
        """)

    if has_sample:
        where.append("""
          EXISTS (
            SELECT 1
            FROM tabaid_samples_sketches x
            WHERE x.ref_sketch = s.id_sketch
              AND x.ref_sample = ANY(%(sample_list)s)
          )
        """)

    if orphan_only:
        where.append("""
          COALESCE(sj.cnt, 0) = 0
          AND COALESCE(poly.cnt, 0) = 0
          AND COALESCE(sec.cnt, 0) = 0
          AND COALESCE(fd.cnt, 0) = 0
          AND COALESCE(sp.cnt, 0) = 0
        """)

    return f"""
      SELECT
        s.id_sketch,
        s.sketch_typ,
        s.author,
        s.datum,
        s.notes,
        jsonb_build_object(
          'sj',     COALESCE(sj.cnt, 0),
          'polygon',COALESCE(poly.cnt, 0),
          'section',COALESCE(sec.cnt, 0),
          'find',   COALESCE(fd.cnt, 0),
          'sample', COALESCE(sp.cnt, 0),
          'sj_ids',
            COALESCE(
              (SELECT jsonb_agg(x.ref_sj ORDER BY x.ref_sj)
               FROM tabaid_sj_sketch x
               WHERE x.ref_sketch = s.id_sketch),
              '[]'::jsonb
            ),
          'polygon_names',
            COALESCE(
              (SELECT jsonb_agg(x.ref_polygon ORDER BY x.ref_polygon)
               FROM tabaid_polygon_sketches x
               WHERE x.ref_sketch = s.id_sketch),
              '[]'::jsonb
            ),
          'section_ids',
            COALESCE(
              (SELECT jsonb_agg(x.ref_section ORDER BY x.ref_section)
               FROM tabaid_section_sketches x
               WHERE x.ref_sketch = s.id_sketch),
              '[]'::jsonb
            ),
          'find_ids',
            COALESCE(
              (SELECT jsonb_agg(x.ref_find ORDER BY x.ref_find)
               FROM tabaid_finds_sketches x
               WHERE x.ref_sketch = s.id_sketch),
              '[]'::jsonb
            ),
          'sample_ids',
            COALESCE(
              (SELECT jsonb_agg(x.ref_sample ORDER BY x.ref_sample)
               FROM tabaid_samples_sketches x
               WHERE x.ref_sketch = s.id_sketch),
              '[]'::jsonb
            )
        ) AS link_counts
      FROM tab_sketches s

      LEFT JOIN (
        SELECT ref_sketch, COUNT(*)::int AS cnt
        FROM tabaid_sj_sketch
        GROUP BY ref_sketch
      ) sj ON sj.ref_sketch = s.id_sketch

      LEFT JOIN (
        SELECT ref_sketch, COUNT(*)::int AS cnt
        FROM tabaid_polygon_sketches
        GROUP BY ref_sketch
      ) poly ON poly.ref_sketch = s.id_sketch

      LEFT JOIN (
        SELECT ref_sketch, COUNT(*)::int AS cnt
        FROM tabaid_section_sketches
        GROUP BY ref_sketch
      ) sec ON sec.ref_sketch = s.id_sketch

      LEFT JOIN (
        SELECT ref_sketch, COUNT(*)::int AS cnt
        FROM tabaid_finds_sketches
        GROUP BY ref_sketch
      ) fd ON fd.ref_sketch = s.id_sketch

      LEFT JOIN (
        SELECT ref_sketch, COUNT(*)::int AS cnt
        FROM tabaid_samples_sketches
        GROUP BY ref_sketch
      ) sp ON sp.ref_sketch = s.id_sketch

      WHERE {" AND ".join(where)}
      ORDER BY s.datum DESC NULLS LAST, s.id_sketch DESC
      LIMIT %(limit)s OFFSET %(offset)s;
    """


def select_sketch_detail_sql():
    return """
      SELECT id_sketch, sketch_typ, author, datum, notes
      FROM tab_sketches
      WHERE id_sketch=%s;
    """

def select_sketch_links_sql():
    return """
      SELECT
        ARRAY(SELECT ref_sj      FROM tabaid_sj_sketch         WHERE ref_sketch=%s ORDER BY ref_sj),
        ARRAY(SELECT ref_polygon FROM tabaid_polygon_sketches  WHERE ref_sketch=%s ORDER BY ref_polygon),
        ARRAY(SELECT ref_section FROM tabaid_section_sketches  WHERE ref_sketch=%s ORDER BY ref_section),
        ARRAY(SELECT ref_find    FROM tabaid_finds_sketches    WHERE ref_sketch=%s ORDER BY ref_find),
        ARRAY(SELECT ref_sample  FROM tabaid_samples_sketches  WHERE ref_sketch=%s ORDER BY ref_sample);
    """

def sketches_stats_sql():
    return """
      SELECT
        (SELECT COUNT(*) FROM tab_sketches) AS total_cnt,
        (SELECT COALESCE(SUM(file_size),0) FROM tab_sketches) AS total_bytes,
        (SELECT COUNT(*) FROM tab_sketches k
          WHERE
            NOT EXISTS (SELECT 1 FROM tabaid_sj_sketch s WHERE s.ref_sketch=k.id_sketch)
            AND NOT EXISTS (SELECT 1 FROM tabaid_polygon_sketches p WHERE p.ref_sketch=k.id_sketch)
            AND NOT EXISTS (SELECT 1 FROM tabaid_section_sketches sc WHERE sc.ref_sketch=k.id_sketch)
            AND NOT EXISTS (SELECT 1 FROM tabaid_finds_sketches f WHERE f.ref_sketch=k.id_sketch)
            AND NOT EXISTS (SELECT 1 FROM tabaid_samples_sketches sa WHERE sa.ref_sketch=k.id_sketch)
        ) AS orphan_cnt;
    """

def sketches_stats_by_type_sql():
    return """
      SELECT sketch_typ, COUNT(*)
      FROM tab_sketches
      GROUP BY sketch_typ
      ORDER BY COUNT(*) DESC, sketch_typ;
    """


# --- search SQLs for sketches module ---
def search_finds_sql():
    return """
      SELECT id_find::text AS id, ('Find ' || id_find::text) AS text
      FROM tab_finds
      WHERE id_find::text ILIKE %s
      ORDER BY id_find DESC
      LIMIT %s OFFSET %s;
    """

def search_samples_sql():
    return """
      SELECT id_sample::text AS id, ('Sample ' || id_sample::text) AS text
      FROM tab_samples
      WHERE id_sample::text ILIKE %s
      ORDER BY id_sample DESC
      LIMIT %s OFFSET %s;
    """

def search_authors_sql():
    return """
      SELECT mail AS id, mail AS text
      FROM gloss_personalia
      WHERE mail ILIKE %s
      ORDER BY mail
      LIMIT %s OFFSET %s;
    """


# -------------------------
# DRAWINGS (tab_drawings)
# -------------------------

def insert_drawing_sql():
    """
    Params:
      (id_drawing, author, datum, notes, mime_type, file_size, checksum_sha256)
    """
    return """
        INSERT INTO tab_drawings (
            id_drawing, author, datum, notes,
            mime_type, file_size, checksum_sha256
        )
        VALUES (
            %s, %s, %s, %s,
            %s, %s, %s
        );
    """

def drawing_exists_sql():
    return "SELECT 1 FROM tab_drawings WHERE id_drawing=%s LIMIT 1;"

def drawing_checksum_exists_sql():
    return "SELECT 1 FROM tab_drawings WHERE checksum_sha256=%s LIMIT 1;"


# --- SEARCHSELECT (id/text) ---

def search_authors_id_text_sql():
    return """
      SELECT mail AS id, mail AS text
      FROM gloss_personalia
      WHERE mail ILIKE %s
      ORDER BY mail
      LIMIT %s OFFSET %s;
    """

def search_sj_id_text_sql():
    return """
      SELECT id_sj::text AS id, ('SJ ' || id_sj::text) AS text
      FROM tab_sj
      WHERE id_sj::text ILIKE %s
      ORDER BY id_sj
      LIMIT %s OFFSET %s;
    """

def search_sections_id_text_sql():
    return """
      SELECT id_section::text AS id, ('Section ' || id_section::text) AS text
      FROM tab_section
      WHERE id_section::text ILIKE %s
      ORDER BY id_section
      LIMIT %s OFFSET %s;
    """


# --- DRAWINGS: page query with optional filters + aggregated link VALUES ---

def select_drawings_page_sql(
    orphan_only: bool,
    has_author: bool,
    has_df: bool,
    has_dt: bool,
    has_sj: bool,
    has_section: bool,
) -> str:
    """
    Page select for drawings incl. aggregated linked entity values.
    Returns columns:
      (id_drawing, author, datum, notes, mime_type, file_size, sj_ids_jsonb, section_ids_jsonb)

    Params dict expected:
      author, date_from, date_to, sj_list, section_list, limit, offset
    """
    where = ["1=1"]

    if has_author:
        where.append("d.author = %(author)s")
    if has_df:
        where.append("d.datum >= %(date_from)s")
    if has_dt:
        where.append("d.datum <= %(date_to)s")

    if has_sj:
        where.append("""
          EXISTS (
            SELECT 1
            FROM tabaid_sj_drawings x
            WHERE x.ref_drawing = d.id_drawing
              AND x.ref_sj = ANY(%(sj_list)s)
          )
        """)

    if has_section:
        where.append("""
          EXISTS (
            SELECT 1
            FROM tabaid_section_drawings x
            WHERE x.ref_drawing = d.id_drawing
              AND x.ref_section = ANY(%(section_list)s)
          )
        """)

    if orphan_only:
        # no links at all
        where.append("(COALESCE(jsonb_array_length(sj.sj_ids), 0) = 0 AND COALESCE(jsonb_array_length(sec.section_ids), 0) = 0)")

    return f"""
      SELECT
        d.id_drawing,
        d.author,
        d.datum,
        d.notes,
        d.mime_type,
        d.file_size,
        COALESCE(sj.sj_ids, '[]'::jsonb)          AS sj_ids,
        COALESCE(sec.section_ids, '[]'::jsonb)    AS section_ids
      FROM tab_drawings d

      LEFT JOIN LATERAL (
        SELECT COALESCE(jsonb_agg(ref_sj ORDER BY ref_sj), '[]'::jsonb) AS sj_ids
        FROM tabaid_sj_drawings
        WHERE ref_drawing = d.id_drawing
      ) sj ON true

      LEFT JOIN LATERAL (
        SELECT COALESCE(jsonb_agg(ref_section ORDER BY ref_section), '[]'::jsonb) AS section_ids
        FROM tabaid_section_drawings
        WHERE ref_drawing = d.id_drawing
      ) sec ON true

      WHERE {" AND ".join(where)}
      ORDER BY d.datum DESC NULLS LAST, d.id_drawing DESC
      LIMIT %(limit)s OFFSET %(offset)s;
    """



def drawings_stats_sql():
    """
    total count, sum bytes, orphan count
    """
    return """
        WITH lc AS (
          SELECT
            d.id_drawing,
            (SELECT COUNT(*) FROM tabaid_sj_drawings x WHERE x.ref_drawing = d.id_drawing) AS sj,
            (SELECT COUNT(*) FROM tabaid_section_drawings y WHERE y.ref_drawing = d.id_drawing) AS section
          FROM tab_drawings d
        )
        SELECT
          (SELECT COUNT(*) FROM tab_drawings) AS total_cnt,
          COALESCE((SELECT SUM(file_size) FROM tab_drawings), 0) AS total_bytes,
          COALESCE((SELECT COUNT(*) FROM lc WHERE (COALESCE(sj,0)+COALESCE(section,0))=0), 0) AS orphan_cnt;
    """

def select_drawing_detail_sql():
    """
    Returns: id_drawing, author, datum(YYYY-MM-DD), notes, mime_type, file_size
    """
    return """
        SELECT
          id_drawing,
          author,
          to_char(datum, 'YYYY-MM-DD') AS datum,
          notes,
          mime_type,
          file_size
        FROM tab_drawings
        WHERE id_drawing=%s
        LIMIT 1;
    """

def select_drawing_links_sql():
    """
    Returns arrays: sj_ids, section_ids
    """
    return """
      SELECT
        COALESCE((SELECT array_agg(ref_sj ORDER BY ref_sj) FROM tabaid_sj_drawings WHERE ref_drawing=%s), '{}'::int[]) AS sj_ids,
        COALESCE((SELECT array_agg(ref_section ORDER BY ref_section) FROM tabaid_section_drawings WHERE ref_drawing=%s), '{}'::int[]) AS section_ids;
    """

def delete_drawing_sql():
    return "DELETE FROM tab_drawings WHERE id_drawing=%s;"

def link_drawing_sj_sql():
    # unique index prevents dupes; ON CONFLICT for safety
    return """
      INSERT INTO tabaid_sj_drawings (ref_drawing, ref_sj)
      VALUES (%s, %s)
      ON CONFLICT DO NOTHING;
    """

def link_drawing_section_sql():
    return """
      INSERT INTO tabaid_section_drawings (ref_section, ref_drawing)
      VALUES (%s, %s)
      ON CONFLICT DO NOTHING;
    """

def unlink_all_drawing_sj_sql():
    return "DELETE FROM tabaid_sj_drawings WHERE ref_drawing=%s;"

def unlink_all_drawing_section_sql():
    return "DELETE FROM tabaid_section_drawings WHERE ref_drawing=%s;"

def update_drawing_meta_sql():
    """
    author, datum, notes
    """
    return """
      UPDATE tab_drawings
      SET author=%s, datum=%s, notes=%s
      WHERE id_drawing=%s;
    """

def update_drawing_file_sql():
    """
    mime_type, file_size, checksum_sha256
    """
    return """
      UPDATE tab_drawings
      SET mime_type=%s, file_size=%s, checksum_sha256=%s
      WHERE id_drawing=%s;
    """

def bulk_delete_drawings_sql():
    return "DELETE FROM tab_drawings WHERE id_drawing = ANY(%s);"

def bulk_update_drawings_meta_sql(set_author: bool, set_date: bool, set_notes: bool):
    sets = []
    if set_author: sets.append("author=%(author)s")
    if set_date: sets.append("datum=%(datum)s")
    if set_notes: sets.append("notes=%(notes)s")
    if not sets:
        # no-op safe
        return "SELECT 1;"
    return f"""
      UPDATE tab_drawings
      SET {", ".join(sets)}
      WHERE id_drawing = ANY(%(ids)s);
    """


# ============================================================
# ANALYZE: DASHBOARD DONUT STATS + DOMAIN RULE QUERIES (DDL-based)
# ============================================================

# ---------------------------
# DONUT STATS (pie charts)
# ---------------------------

def stats_polygons_by_order_sql():
    """
    Donut: polygons by nesting depth (order).
    depth=1 => root polygons (parent_name IS NULL)
    """
    return """
        WITH RECURSIVE t AS (
          SELECT polygon_name, parent_name, 1 AS depth
          FROM tab_polygons
          WHERE parent_name IS NULL
          UNION ALL
          SELECT p.polygon_name, p.parent_name, t.depth + 1
          FROM tab_polygons p
          JOIN t ON t.polygon_name = p.parent_name
        ),
        allp AS (
          -- in case of any "orphan" rows (shouldn't happen due FK), include them as depth=1
          SELECT p.polygon_name, COALESCE(t.depth, 1) AS depth
          FROM tab_polygons p
          LEFT JOIN t ON t.polygon_name = p.polygon_name
        )
        SELECT ('order ' || depth::text) AS label, COUNT(*)::bigint AS value
        FROM allp
        GROUP BY depth
        ORDER BY depth;
    """


def stats_sj_by_type_sql():
    return """
        SELECT COALESCE(NULLIF(sj_typ,''), '(empty)') AS label, COUNT(*)::bigint AS value
        FROM tab_sj
        GROUP BY COALESCE(NULLIF(sj_typ,''), '(empty)')
        ORDER BY COUNT(*) DESC, label;
    """

def stats_objects_by_su_count_buckets_sql():
    """
    Donut: objects grouped by how many SUs they contain (0,1,2,3-4,5+).
    """
    return """
        WITH c AS (
          SELECT
            o.id_object,
            COUNT(s.id_sj)::int AS su_cnt
          FROM tab_object o
          LEFT JOIN tab_sj s ON s.ref_object = o.id_object
          GROUP BY o.id_object
        )
        SELECT bucket AS label, COUNT(*)::bigint AS value
        FROM (
          SELECT
            CASE
              WHEN su_cnt = 0 THEN '0'
              WHEN su_cnt = 1 THEN '1'
              WHEN su_cnt = 2 THEN '2'
              WHEN su_cnt BETWEEN 3 AND 4 THEN '3-4'
              ELSE '5+'
            END AS bucket
          FROM c
        ) x
        GROUP BY bucket
        ORDER BY
          CASE bucket
            WHEN '0' THEN 0
            WHEN '1' THEN 1
            WHEN '2' THEN 2
            WHEN '3-4' THEN 3
            ELSE 4
          END;
    """


def stats_sections_by_su_count_buckets_sql():
    """
    Donut: sections grouped by number of linked SUs (0,1,2,3-4,5+).
    """
    return """
        WITH c AS (
          SELECT
            s.id_section,
            COUNT(x.ref_sj)::int AS su_cnt
          FROM tab_section s
          LEFT JOIN tabaid_sj_section x ON x.ref_section = s.id_section
          GROUP BY s.id_section
        )
        SELECT bucket AS label, COUNT(*)::bigint AS value
        FROM (
          SELECT
            CASE
              WHEN su_cnt = 0 THEN '0'
              WHEN su_cnt = 1 THEN '1'
              WHEN su_cnt = 2 THEN '2'
              WHEN su_cnt BETWEEN 3 AND 4 THEN '3-4'
              ELSE '5+'
            END AS bucket
          FROM c
        ) x
        GROUP BY bucket
        ORDER BY
          CASE bucket
            WHEN '0' THEN 0
            WHEN '1' THEN 1
            WHEN '2' THEN 2
            WHEN '3-4' THEN 3
            ELSE 4
          END;
    """

def stats_photograms_by_type_sql():
    return """
        SELECT photogram_typ AS label, COUNT(*)::bigint AS value
        FROM tab_photograms
        GROUP BY photogram_typ
        ORDER BY COUNT(*) DESC, label;
    """

# ----------------------------
# ANALYZE: DOMAIN RULES (lists)
# ----------------------------

# --- ANALYZE / STATS -------------------------------------------------

def stats_polygons_by_row_sql():
    return """
        SELECT
          SUM(CASE WHEN parent_name IS NULL THEN 1 ELSE 0 END)::int AS row1,
          SUM(CASE WHEN parent_name IS NOT NULL THEN 1 ELSE 0 END)::int AS row2
        FROM tab_polygons;
    """


def stats_su_by_type_sql():
    return """
        SELECT COALESCE(NULLIF(LOWER(sj_typ), ''), 'unknown') AS sj_typ, COUNT(*)::int
        FROM tab_sj
        GROUP BY 1
        ORDER BY 2 DESC, 1;
    """


def stats_su_by_documentation_sql():
    return """
        SELECT
          COUNT(*) FILTER (WHERE docu_plan IS TRUE AND docu_vertical IS TRUE)::int,
          COUNT(*) FILTER (WHERE docu_plan IS TRUE AND docu_vertical IS NOT TRUE)::int,
          COUNT(*) FILTER (WHERE docu_plan IS NOT TRUE AND docu_vertical IS TRUE)::int,
          COUNT(*) FILTER (WHERE docu_plan IS NOT TRUE AND docu_vertical IS NOT TRUE)::int
        FROM tab_sj;
    """


def stats_su_by_excav_extent_sql():
    return """
        SELECT
          CASE
            WHEN excav_extent IS NULL THEN 'Unknown'
            ELSE excav_extent::text || '%'
          END AS label,
          COUNT(*)::int
        FROM tab_sj
        GROUP BY excav_extent
        ORDER BY excav_extent DESC NULLS LAST;
    """


def stats_su_by_excav_completeness_sql():
    return """
        SELECT
          COUNT(*) FILTER (WHERE excav_extent = 100)::int AS fully_excavated,
          COUNT(*) FILTER (WHERE excav_extent < 100)::int AS not_fully_excavated
        FROM tab_sj;
    """


def stats_negatives_by_fill_count_sql():
    """Distribution of negative SUs by their exact number of fills, including zero."""
    return """
        WITH fill_counts AS (
            SELECT n.id_sj, COUNT(f.ref_fill) AS fill_count
            FROM tab_sj n
            LEFT JOIN tabaid_sj_fill f ON f.ref_negative = n.id_sj
            WHERE n.sj_typ = 'negativ'
            GROUP BY n.id_sj
        )
        SELECT CAST(fill_count AS text) AS label, COUNT(*) AS negative_count
        FROM fill_counts
        GROUP BY fill_count
        ORDER BY fill_count;
    """


def stats_objects_by_type_sql():
    return """
        SELECT COALESCE(NULLIF(object_typ,''), 'unknown') AS object_typ, COUNT(*)::int
        FROM tab_object
        GROUP BY 1
        ORDER BY 2 DESC, 1;
    """


def stats_objects_by_su_count_bucket_sql():
    """
    Pie: objects grouped by how many SUs they contain (0,1,2,3,4,5+).
    Returns rows: (bucket_label, count)
    """
    return """
        WITH x AS (
          SELECT
            o.id_object,
            COUNT(s.id_sj)::int AS su_cnt
          FROM tab_object o
          LEFT JOIN tab_sj s ON s.ref_object = o.id_object
          GROUP BY o.id_object
        )
        SELECT bucket, COUNT(*)::int
        FROM (
          SELECT
            CASE
              WHEN su_cnt = 0 THEN '0'
              WHEN su_cnt = 1 THEN '1'
              WHEN su_cnt = 2 THEN '2'
              WHEN su_cnt = 3 THEN '3'
              WHEN su_cnt = 4 THEN '4'
              ELSE '5+'
            END AS bucket
          FROM x
        ) t
        GROUP BY bucket
        ORDER BY
          CASE bucket
            WHEN '0' THEN 0
            WHEN '1' THEN 1
            WHEN '2' THEN 2
            WHEN '3' THEN 3
            WHEN '4' THEN 4
            ELSE 5
          END;
    """



def stats_sections_by_type_sql():
    return """
        SELECT section_type::text, COUNT(*)::int
        FROM tab_section
        GROUP BY 1
        ORDER BY 2 DESC, 1;
    """


def stats_sections_by_su_count_bucket_sql():
    """
    Pie: sections grouped by number of linked SUs (0,1,2,3,4,5+).
    Returns: (bucket, count)
    """
    return """
        WITH x AS (
          SELECT
            s.id_section,
            COUNT(l.ref_sj)::int AS su_cnt
          FROM tab_section s
          LEFT JOIN tabaid_sj_section l ON l.ref_section = s.id_section
          GROUP BY s.id_section
        )
        SELECT bucket, COUNT(*)::int
        FROM (
          SELECT
            CASE
              WHEN su_cnt = 0 THEN '0'
              WHEN su_cnt = 1 THEN '1'
              WHEN su_cnt = 2 THEN '2'
              WHEN su_cnt = 3 THEN '3'
              WHEN su_cnt = 4 THEN '4'
              ELSE '5+'
            END AS bucket
          FROM x
        ) t
        GROUP BY bucket
        ORDER BY
          CASE bucket
            WHEN '0' THEN 0
            WHEN '1' THEN 1
            WHEN '2' THEN 2
            WHEN '3' THEN 3
            WHEN '4' THEN 4
            ELSE 5
          END;
    """



def stats_photos_by_type_sql():
    return """
        SELECT COALESCE(NULLIF(LOWER(photo_typ), ''), 'unknown') AS photo_typ, COUNT(*)::int
        FROM tab_photos
        GROUP BY 1
        ORDER BY 2 DESC, 1;
    """


def stats_sketches_by_type_sql():
    return """
        SELECT COALESCE(NULLIF(LOWER(sketch_typ), ''), 'unknown') AS sketch_typ, COUNT(*)::int
        FROM tab_sketches
        GROUP BY 1
        ORDER BY 2 DESC, 1;
    """


def stats_photograms_vs_drawings_sql():
    return """
        SELECT
          (SELECT COUNT(*)::int FROM tab_photograms) AS photograms,
          (SELECT COUNT(*)::int FROM tab_drawings)  AS drawings;
    """


def stats_finds_by_type_sql():
    return """
        SELECT ref_find_type::text, COUNT(*)::int
        FROM tab_finds
        GROUP BY 1
        ORDER BY 2 DESC, 1;
    """


def stats_samples_by_type_sql():
    return """
        SELECT ref_sample_type::text, COUNT(*)::int
        FROM tab_samples
        GROUP BY 1
        ORDER BY 2 DESC, 1;
    """


# --- ANALYZE RULES ----------------------------------------------------

def rule_polygons_without_su_sql():
    return """
        SELECT p.polygon_name
        FROM tab_polygons p
        LEFT JOIN (SELECT DISTINCT ref_polygon FROM tabaid_sj_polygon) x
          ON x.ref_polygon = p.polygon_name
        WHERE x.ref_polygon IS NULL
        ORDER BY p.polygon_name;
    """


def rule_polygons_overlap_same_row_sql():
    # same nesting row: (parent_name IS NULL) boolean equality
    return """
        WITH p AS (
          SELECT polygon_name, parent_name, geom_top, geom_bottom
          FROM tab_polygons
        ),
        pairs_top AS (
          SELECT a.polygon_name AS a, b.polygon_name AS b
          FROM p a
          JOIN p b ON a.polygon_name < b.polygon_name
          WHERE (a.parent_name IS NULL) = (b.parent_name IS NULL)
            AND a.geom_top IS NOT NULL AND b.geom_top IS NOT NULL
            AND ST_Intersects(a.geom_top, b.geom_top)
            AND (ST_Overlaps(a.geom_top, b.geom_top) OR ST_Area(ST_Intersection(a.geom_top, b.geom_top)) > 0)
        ),
        pairs_bottom AS (
          SELECT a.polygon_name AS a, b.polygon_name AS b
          FROM p a
          JOIN p b ON a.polygon_name < b.polygon_name
          WHERE (a.parent_name IS NULL) = (b.parent_name IS NULL)
            AND a.geom_bottom IS NOT NULL AND b.geom_bottom IS NOT NULL
            AND ST_Intersects(a.geom_bottom, b.geom_bottom)
            AND (ST_Overlaps(a.geom_bottom, b.geom_bottom) OR ST_Area(ST_Intersection(a.geom_bottom, b.geom_bottom)) > 0)
        )
        SELECT 'top' AS side, a, b FROM pairs_top
        UNION ALL
        SELECT 'bottom' AS side, a, b FROM pairs_bottom
        ORDER BY side, a, b;
    """


def rule_polygons_missing_edges_sql():
    return """
        SELECT
            p.polygon_name,
            EXISTS (
              SELECT 1
              FROM tab_polygon_geopts_binding_top bt
              WHERE bt.ref_polygon = p.polygon_name
            ) AS has_top_binding,
            (p.geom_top IS NOT NULL) AS has_top_geom,
            EXISTS (
              SELECT 1
              FROM tab_polygon_geopts_binding_bottom bb
              WHERE bb.ref_polygon = p.polygon_name
            ) AS has_bottom_binding,
            (p.geom_bottom IS NOT NULL) AS has_bottom_geom
        FROM tab_polygons p
        WHERE
            p.geom_top IS NULL
            OR p.geom_bottom IS NULL
            OR NOT EXISTS (
              SELECT 1
              FROM tab_polygon_geopts_binding_top bt
              WHERE bt.ref_polygon = p.polygon_name
            )
            OR NOT EXISTS (
              SELECT 1
              FROM tab_polygon_geopts_binding_bottom bb
              WHERE bb.ref_polygon = p.polygon_name
            )
        ORDER BY polygon_name;
    """


def rule_polygons_bottom_outside_top_sql():
    return """
        WITH checked AS (
          SELECT
            polygon_name,
            ST_Area(ST_Difference(geom_bottom, geom_top)) AS outside_area
          FROM tab_polygons
          WHERE geom_top IS NOT NULL
            AND geom_bottom IS NOT NULL
            AND NOT ST_CoveredBy(geom_bottom, geom_top)
        )
        SELECT
          polygon_name,
          ROUND(outside_area::numeric, 3) AS outside_area
        FROM checked
        WHERE outside_area > 0.0001
        ORDER BY polygon_name;
    """


def rule_polygons_missing_geopts_sql():
    return """
        WITH ranges AS (
          SELECT ref_polygon, 'top'::text AS side, pts_from, pts_to
          FROM tab_polygon_geopts_binding_top
          UNION ALL
          SELECT ref_polygon, 'bottom'::text AS side, pts_from, pts_to
          FROM tab_polygon_geopts_binding_bottom
        ),
        expected AS (
          SELECT ref_polygon, side, generate_series(pts_from, pts_to) AS id_pts
          FROM ranges
        ),
        missing AS (
          SELECT e.ref_polygon, e.side, e.id_pts
          FROM expected e
          LEFT JOIN tab_geopts g ON g.id_pts = e.id_pts
          WHERE g.id_pts IS NULL
        )
        SELECT
          ref_polygon,
          side,
          ARRAY_AGG(id_pts ORDER BY id_pts) AS missing_geopt_ids
        FROM missing
        GROUP BY ref_polygon, side
        ORDER BY ref_polygon, side;
    """


def rule_su_without_photo_sql():
    return """
        SELECT s.id_sj
        FROM tab_sj s
        LEFT JOIN (SELECT DISTINCT ref_sj FROM tabaid_photo_sj) p ON p.ref_sj = s.id_sj
        WHERE p.ref_sj IS NULL
        ORDER BY s.id_sj;
    """


def rule_su_without_sketch_sql():
    return """
        SELECT s.id_sj
        FROM tab_sj s
        LEFT JOIN (SELECT DISTINCT ref_sj FROM tabaid_sj_sketch) k ON k.ref_sj = s.id_sj
        WHERE k.ref_sj IS NULL
        ORDER BY s.id_sj;
    """


def rule_su_without_any_documentation_sql():
    return """
        SELECT s.id_sj
        FROM tab_sj s
        WHERE
          NOT EXISTS (SELECT 1 FROM tabaid_photo_sj p WHERE p.ref_sj = s.id_sj)
          AND NOT EXISTS (SELECT 1 FROM tabaid_photogram_sj pg WHERE pg.ref_sj = s.id_sj)
          AND NOT EXISTS (SELECT 1 FROM tabaid_sj_drawings d WHERE d.ref_sj = s.id_sj)
          AND NOT EXISTS (SELECT 1 FROM tabaid_sj_sketch k WHERE k.ref_sj = s.id_sj)
        ORDER BY s.id_sj;
    """


def _rule_su_missing_attributes_sql(table, pk, su_type, fields):
    # All identifiers and labels are fixed by the three callers below.
    # Web forms also store blank strings; preserve false and zero as real values.
    predicates = {
        field: f'''NULLIF(BTRIM(CAST(d."{field}" AS text), CHR(32) || CHR(9) || CHR(10) || CHR(13)), '') IS NULL'''
        for field in fields
    }
    missing = ", ".join(f"CASE WHEN {predicates[field]} THEN '{field}' END" for field in fields)
    condition = " OR ".join(predicates.values())
    return f"""
        SELECT s.id_sj, CONCAT_WS(', ', {missing}) AS missing_attributes
        FROM tab_sj s
        LEFT JOIN {table} d ON d.{pk} = s.id_sj
        WHERE s.sj_typ = '{su_type}' AND ({condition})
        ORDER BY s.id_sj;
    """


def rule_deposits_missing_attributes_sql():
    return _rule_su_missing_attributes_sql("tab_sj_deposit", "id_deposit", "deposit", (
        "deposit_typ", "color", "boundary_visibility", "structure", "compactness", "deposit_removed",
    ))


def rule_negatives_missing_attributes_sql():
    return _rule_su_missing_attributes_sql("tab_sj_negativ", "id_negativ", "negativ", (
        "negativ_typ", "ident_niveau_cut", "shape_plan", "shape_sides", "shape_bottom",
    ))


def rule_structures_missing_attributes_sql():
    return _rule_su_missing_attributes_sql("tab_sj_structure", "id_structure", "structure", (
        "structure_typ", "construction_typ", "binder", "basic_material", "length_m", "width_m", "height_m",
    ))


def rule_su_unknown_excav_extent_sql():
    return """
        SELECT id_sj
        FROM tab_sj
        WHERE excav_extent IS NULL
        ORDER BY id_sj;
    """


def rule_su_without_plan_or_vertical_sql():
    return """
        SELECT id_sj, COALESCE(docu_plan, false), COALESCE(docu_vertical, false)
        FROM tab_sj
        WHERE docu_plan IS NOT TRUE AND docu_vertical IS NOT TRUE
        ORDER BY id_sj;
    """


def rule_su_without_relation_sql():
    return """
        SELECT s.id_sj
        FROM tab_sj s
        LEFT JOIN (
          SELECT ref_sj1 AS sj FROM tab_sj_stratigraphy
          UNION
          SELECT ref_sj2 AS sj FROM tab_sj_stratigraphy
        ) rel ON rel.sj = s.id_sj
        WHERE rel.sj IS NULL
        ORDER BY s.id_sj;
    """


def rule_su_without_polygon_sql():
    return """
        SELECT s.id_sj
        FROM tab_sj s
        WHERE NOT EXISTS (
          SELECT 1
          FROM tabaid_sj_polygon p
          WHERE p.ref_sj = s.id_sj
        )
        ORDER BY s.id_sj;
    """


def rule_objects_without_su_sql():
    return """
        SELECT o.id_object
        FROM tab_object o
        WHERE NOT EXISTS (
          SELECT 1
          FROM tab_sj s
          WHERE s.ref_object = o.id_object
        )
        ORDER BY o.id_object;
    """


def rule_sections_without_su_sql():
    return """
        SELECT s.id_section
        FROM tab_section s
        LEFT JOIN (SELECT DISTINCT ref_section FROM tabaid_sj_section) x ON x.ref_section = s.id_section
        WHERE x.ref_section IS NULL
        ORDER BY s.id_section;
    """


def rule_sections_without_photo_sql():
    return """
        SELECT s.id_section
        FROM tab_section s
        LEFT JOIN (SELECT DISTINCT ref_section FROM tabaid_section_photos) p ON p.ref_section = s.id_section
        WHERE p.ref_section IS NULL
        ORDER BY s.id_section;
    """


def rule_sections_without_sketch_sql():
    return """
        SELECT s.id_section
        FROM tab_section s
        LEFT JOIN (SELECT DISTINCT ref_section FROM tabaid_section_sketches) k ON k.ref_section = s.id_section
        WHERE k.ref_section IS NULL
        ORDER BY s.id_section;
    """


def rule_sections_without_any_documentation_sql():
    return """
        SELECT s.id_section
        FROM tab_section s
        WHERE
          NOT EXISTS (SELECT 1 FROM tabaid_section_photos p WHERE p.ref_section = s.id_section)
          AND NOT EXISTS (SELECT 1 FROM tabaid_section_photograms pg WHERE pg.ref_section = s.id_section)
          AND NOT EXISTS (SELECT 1 FROM tabaid_section_drawings d WHERE d.ref_section = s.id_section)
          AND NOT EXISTS (SELECT 1 FROM tabaid_section_sketches k WHERE k.ref_section = s.id_section)
        ORDER BY s.id_section;
    """


def rule_orphan_photos_sql():
    return """
        SELECT p.id_photo
        FROM tab_photos p
        WHERE
          NOT EXISTS (SELECT 1 FROM tabaid_photo_sj x WHERE x.ref_photo=p.id_photo)
          AND NOT EXISTS (SELECT 1 FROM tabaid_polygon_photos pp WHERE pp.ref_photo=p.id_photo)
          AND NOT EXISTS (SELECT 1 FROM tabaid_section_photos sp WHERE sp.ref_photo=p.id_photo)
          AND NOT EXISTS (SELECT 1 FROM tabaid_finds_photos fp WHERE fp.ref_photo=p.id_photo)
          AND NOT EXISTS (SELECT 1 FROM tabaid_samples_photos sap WHERE sap.ref_photo=p.id_photo)
        ORDER BY p.id_photo;
    """


def rule_orphan_sketches_sql():
    return """
        SELECT s.id_sketch
        FROM tab_sketches s
        WHERE
          NOT EXISTS (SELECT 1 FROM tabaid_sj_sketch x WHERE x.ref_sketch=s.id_sketch)
          AND NOT EXISTS (SELECT 1 FROM tabaid_polygon_sketches pp WHERE pp.ref_sketch=s.id_sketch)
          AND NOT EXISTS (SELECT 1 FROM tabaid_section_sketches sp WHERE sp.ref_sketch=s.id_sketch)
          AND NOT EXISTS (SELECT 1 FROM tabaid_finds_sketches fp WHERE fp.ref_sketch=s.id_sketch)
          AND NOT EXISTS (SELECT 1 FROM tabaid_samples_sketches sap WHERE sap.ref_sketch=s.id_sketch)
        ORDER BY s.id_sketch;
    """


def rule_orphan_drawings_sql():
    return """
        SELECT d.id_drawing
        FROM tab_drawings d
        WHERE
          NOT EXISTS (SELECT 1 FROM tabaid_sj_drawings x WHERE x.ref_drawing=d.id_drawing)
          AND NOT EXISTS (SELECT 1 FROM tabaid_section_drawings sp WHERE sp.ref_drawing=d.id_drawing)
        ORDER BY d.id_drawing;
    """


def rule_orphan_photograms_sql():
    return """
        SELECT p.id_photogram
        FROM tab_photograms p
        WHERE
          NOT EXISTS (SELECT 1 FROM tabaid_photogram_sj x WHERE x.ref_photogram=p.id_photogram)
          AND NOT EXISTS (SELECT 1 FROM tabaid_polygon_photograms pp WHERE pp.ref_photogram=p.id_photogram)
          AND NOT EXISTS (SELECT 1 FROM tabaid_section_photograms sp WHERE sp.ref_photogram=p.id_photogram)
          AND NOT EXISTS (SELECT 1 FROM tabaid_photogram_geopts gp WHERE gp.ref_photogram=p.id_photogram)
        ORDER BY p.id_photogram;
    """


def rule_geopts_outside_srid_envelope_sql():
    return """
        WITH checked AS (
          SELECT
            g.id_pts,
            g.x,
            g.y,
            g.h,
            CASE
              WHEN g.pts_geom IS NULL THEN NULL
              ELSE ST_SRID(g.pts_geom)
            END AS srid,
            CASE
              WHEN g.pts_geom IS NULL THEN 'missing geometry'
              WHEN ST_SRID(g.pts_geom) = 4326
                   AND NOT (g.x BETWEEN -180 AND 180 AND g.y BETWEEN -90 AND 90)
                THEN 'outside EPSG:4326 lon/lat envelope'
              WHEN ST_SRID(g.pts_geom) = 3857
                   AND NOT (
                     g.x BETWEEN -20037508.342789244 AND 20037508.342789244
                     AND g.y BETWEEN -20037508.342789244 AND 20037508.342789244
                   )
                THEN 'outside EPSG:3857 Web Mercator envelope'
              WHEN ST_SRID(g.pts_geom) BETWEEN 32601 AND 32660
                   AND NOT (g.x BETWEEN 100000 AND 900000 AND g.y BETWEEN 0 AND 10000000)
                THEN 'outside UTM north envelope'
              WHEN ST_SRID(g.pts_geom) = 5514
                   AND NOT (g.x BETWEEN -950000 AND -400000 AND g.y BETWEEN -1300000 AND -900000)
                THEN 'outside broad EPSG:5514 S-JTSK envelope'
              WHEN ST_SRID(g.pts_geom) = 3035
                   AND NOT (g.x BETWEEN 1000000 AND 7500000 AND g.y BETWEEN 500000 AND 5500000)
                THEN 'outside broad EPSG:3035 Europe envelope'
              ELSE NULL
            END AS reason
          FROM tab_geopts g
        )
        SELECT id_pts, x, y, h, srid, reason
        FROM checked
        WHERE reason IS NOT NULL
        ORDER BY id_pts;
    """

#### 
# REPORTS SECTION
####

# -------------------------------------------------------------------
# REPORTING: SJ cards (1 SJ = 1 page)
# ref_sj1 < ref_sj2 means: SJ1 is BELOW SJ2
# -------------------------------------------------------------------

from app.utils.media_map import MEDIA_TABLES, LINK_TABLES_SJ


def report_sj_cards_list_sj_sql():
    """
    Reuse existing SQL used for media select.
    Returns rows (id_sj, sj_typ, description); report takes only id_sj.
    """
    return list_su_for_media_select_sql()


def report_sj_cards_detail_sql():
    """
    SJ detail for report card.

    Includes:
      - tab_sj base fields
      - 1:1 type-specific tables via LEFT JOIN (deposit/negativ/structure)
      - stratigraphy aggregated into ABOVE / BELOW / EQUAL lists, using rule:
            ref_sj1 < ref_sj2 => sj1 below sj2
    """
    return """
        SELECT
            s.id_sj,
            COALESCE(s.sj_typ, '')            AS sj_typ,
            COALESCE(s.description, '')       AS description,
            COALESCE(s.interpretation, '')    AS interpretation,
            COALESCE(s.author, '')            AS author,
            s.recorded                         AS recorded,
            s.excav_extent                     AS excav_extent,
            COALESCE(s.docu_plan, false)      AS docu_plan,
            COALESCE(s.docu_vertical, false)  AS docu_vertical,
            s.ref_object                       AS ref_object,

            -- Which 1:1 type table exists
            CASE
              WHEN d.id_deposit    IS NOT NULL THEN 'deposit'
              WHEN n.id_negativ    IS NOT NULL THEN 'negativ'
              WHEN st.id_structure IS NOT NULL THEN 'structure'
              ELSE ''
            END AS sj_subtype,

            -- deposit 1:1
            COALESCE(d.deposit_typ, '')           AS deposit_typ,
            COALESCE(d.color, '')                 AS deposit_color,
            COALESCE(d.boundary_visibility, '')   AS deposit_boundary_visibility,
            COALESCE(d."structure", '')           AS deposit_structure,
            COALESCE(d.compactness, '')           AS deposit_compactness,
            COALESCE(d.deposit_removed, '')       AS deposit_removed,

            -- negativ 1:1
            COALESCE(n.negativ_typ, '')           AS negativ_typ,
            COALESCE(n.ident_niveau_cut, false)   AS negativ_ident_niveau_cut,
            COALESCE(n.shape_plan, '')            AS negativ_shape_plan,
            COALESCE(n.shape_sides, '')           AS negativ_shape_sides,
            COALESCE(n.shape_bottom, '')          AS negativ_shape_bottom,

            -- structure 1:1
            COALESCE(st.structure_typ, '')        AS structure_typ,
            COALESCE(st.construction_typ, '')     AS structure_construction_typ,
            COALESCE(st.binder, '')               AS structure_binder,
            COALESCE(st.basic_material, '')       AS structure_basic_material,
            st.length_m                           AS structure_length_m,
            st.width_m                            AS structure_width_m,
            st.height_m                           AS structure_height_m,

            -- Stratigraphy aggregated:
            -- ABOVE current SJ:
            --   (a) current is ref_sj1 and relation '<' => current below ref_sj2 => ref_sj2 above current
            --   (b) current is ref_sj2 and relation '>' => ref_sj1 above current
            COALESCE((
              SELECT string_agg(x.val, ', ' ORDER BY x.val::int)
              FROM (
                SELECT r.ref_sj2::text AS val
                  FROM tab_sj_stratigraphy r
                 WHERE r.ref_sj1 = s.id_sj AND r.relation = '<'
                UNION
                SELECT r.ref_sj1::text AS val
                  FROM tab_sj_stratigraphy r
                 WHERE r.ref_sj2 = s.id_sj AND r.relation = '>'
              ) x
            ), '') AS strat_above,

            -- BELOW current SJ:
            --   (a) current is ref_sj1 and relation '>' => current above ref_sj2 => ref_sj2 below current
            --   (b) current is ref_sj2 and relation '<' => ref_sj1 below current
            COALESCE((
              SELECT string_agg(x.val, ', ' ORDER BY x.val::int)
              FROM (
                SELECT r.ref_sj2::text AS val
                  FROM tab_sj_stratigraphy r
                 WHERE r.ref_sj1 = s.id_sj AND r.relation = '>'
                UNION
                SELECT r.ref_sj1::text AS val
                  FROM tab_sj_stratigraphy r
                 WHERE r.ref_sj2 = s.id_sj AND r.relation = '<'
              ) x
            ), '') AS strat_below,

            -- EQUAL current SJ (either direction)
            COALESCE((
              SELECT string_agg(x.val, ', ' ORDER BY x.val::int)
              FROM (
                SELECT r.ref_sj2::text AS val
                  FROM tab_sj_stratigraphy r
                 WHERE r.ref_sj1 = s.id_sj AND r.relation = '='
                UNION
                SELECT r.ref_sj1::text AS val
                  FROM tab_sj_stratigraphy r
                 WHERE r.ref_sj2 = s.id_sj AND r.relation = '='
              ) x
            ), '') AS strat_equal

        FROM tab_sj s
        LEFT JOIN tab_sj_deposit   d  ON d.id_deposit    = s.id_sj
        LEFT JOIN tab_sj_negativ   n  ON n.id_negativ    = s.id_sj
        LEFT JOIN tab_sj_structure st ON st.id_structure = s.id_sj
        WHERE s.id_sj = %s;
    """


def report_sj_cards_media_ids_sql(kind: str):
    """
    Generic SQL for media IDs attached to SJ (photos/sketches/drawings/photograms),
    built from app/utils/media_map.py.
    """
    if kind not in MEDIA_TABLES:
        raise KeyError(f"Unknown media kind: {kind}")
    if kind not in LINK_TABLES_SJ:
        raise KeyError(f"Missing SJ link mapping for kind: {kind}")

    media = MEDIA_TABLES[kind]
    link = LINK_TABLES_SJ[kind]

    media_table = media["table"]
    id_col = media["id_col"]

    link_table = link["table"]
    fk_media = link["fk_media"]
    fk_sj = link["fk_sj"]

    return f"""
        SELECT m.{id_col}
        FROM {media_table} m
        JOIN {link_table} x ON x.{fk_media} = m.{id_col}
        WHERE x.{fk_sj} = %s
        ORDER BY m.{id_col} DESC;
    """


def report_sj_cards_finds_count_sql():
    return "SELECT COUNT(*) FROM tab_finds WHERE ref_sj = %s;"


def report_sj_cards_finds_sum_count_sql():
    return "SELECT COALESCE(SUM(count),0) FROM tab_finds WHERE ref_sj = %s;"


def report_sj_cards_samples_count_sql():
    return "SELECT COUNT(*) FROM tab_samples WHERE ref_sj = %s;"


def report_sj_cards_finds_top_sql(limit: int = 3):
    return f"""
        SELECT id_find, ref_find_type, count, box
        FROM tab_finds
        WHERE ref_sj = %s
        ORDER BY id_find DESC
        LIMIT {int(limit)};
    """


def report_sj_cards_samples_top_sql(limit: int = 3):
    return f"""
        SELECT id_sample, ref_sample_type
        FROM tab_samples
        WHERE ref_sj = %s
        ORDER BY id_sample DESC
        LIMIT {int(limit)};
    """





#####
# SQLs for POLYGON reporting cards
#####

def report_polygon_cards_list_polygons_sql():
    """
    List polygon names for report/export.
    """
    return """
        SELECT polygon_name
        FROM tab_polygons
        ORDER BY polygon_name;
    """


def report_polygon_cards_detail_sql():
    """
    One polygon detail row for PDF/XLSX.
    Params: (polygon_name,)
    NOTE: We intentionally do NOT export geometry itself, only derived attributes.
    """
    return """
        SELECT
            p.polygon_name,
            p.parent_name,
            p.allocation_reason::text AS allocation_reason,
            p.notes,

            (p.geom_top IS NOT NULL)    AS has_geom_top,
            (p.geom_bottom IS NOT NULL) AS has_geom_bottom,

            COALESCE(ST_NPoints(p.geom_top), 0)    AS npoints_top,
            COALESCE(ST_NPoints(p.geom_bottom), 0) AS npoints_bottom,

            (COALESCE(ST_NPoints(p.geom_top), 0) +
             COALESCE(ST_NPoints(p.geom_bottom), 0)) AS npoints_total,

            NULLIF(ST_SRID(COALESCE(p.geom_top, p.geom_bottom)), 0) AS srid,

            -- Optional: planar area (SRID 5514 => meters; area in m^2)
            CASE WHEN p.geom_top IS NOT NULL THEN ST_Area(p.geom_top) ELSE NULL END      AS area_top_m2,
            CASE WHEN p.geom_bottom IS NOT NULL THEN ST_Area(p.geom_bottom) ELSE NULL END AS area_bottom_m2

        FROM tab_polygons p
        WHERE p.polygon_name = %s;
    """


def report_polygon_cards_bindings_top_sql():
    """Params: (polygon_name,)"""
    return """
        SELECT pts_from, pts_to
        FROM tab_polygon_geopts_binding_top
        WHERE ref_polygon = %s
        ORDER BY pts_from, pts_to;
    """


def report_polygon_cards_bindings_bottom_sql():
    """Params: (polygon_name,)"""
    return """
        SELECT pts_from, pts_to
        FROM tab_polygon_geopts_binding_bottom
        WHERE ref_polygon = %s
        ORDER BY pts_from, pts_to;
    """


def report_polygon_cards_sj_ids_sql():
    """Params: (polygon_name,)"""
    return """
        SELECT ref_sj
        FROM tabaid_sj_polygon
        WHERE ref_polygon = %s
        ORDER BY ref_sj;
    """


def report_polygon_cards_media_ids_sql(kind: str):
    """
    Return media IDs bound to polygon, per kind.
    Params: (polygon_name,)
    """
    kind = (kind or "").strip().lower()

    if kind == "photos":
        return """
            SELECT ref_photo
            FROM tabaid_polygon_photos
            WHERE ref_polygon = %s
            ORDER BY ref_photo;
        """
    if kind == "photograms":
        return """
            SELECT ref_photogram
            FROM tabaid_polygon_photograms
            WHERE ref_polygon = %s
            ORDER BY ref_photogram;
        """
    if kind == "sketches":
        return """
            SELECT ref_sketch
            FROM tabaid_polygon_sketches
            WHERE ref_polygon = %s
            ORDER BY ref_sketch;
        """

    # fallback: no rows
    return "SELECT NULL WHERE FALSE;"


####
# --- objects_cards report SQLs  ---
###

def report_objects_cards_list_objects_sql():
    return """
        SELECT id_object
        FROM tab_object
        ORDER BY id_object;
    """


def report_objects_cards_detail_sql():
    """
    Params: (id_object,)
    Returns base object + aggregated sj_ids.
    """
    return """
        SELECT
            o.id_object,
            o.object_typ,
            o.superior_object,
            o.notes,
            ARRAY(
                SELECT s.id_sj
                FROM tab_sj s
                WHERE s.ref_object = o.id_object
                ORDER BY s.id_sj
            ) AS sj_ids
        FROM tab_object o
        WHERE o.id_object = %s;
    """


def report_objects_cards_inhum_grave_sql():
    """
    Params: (id_object,)
    Returns None if not present.
    """
    return """
        SELECT
            preservation,
            orientation_dir,
            bone_map,
            notes_grave,
            anthropo_present,
            burial_box_type
        FROM tab_object_inhum_grave
        WHERE id_object = %s;
    """

###
# --- sections_cards report SQLs ---
### queries for reporting sections

def report_sections_cards_list_sections_sql():
    return """
        SELECT id_section
        FROM tab_section
        ORDER BY id_section;
    """


def report_sections_cards_detail_sql():
    """
    Returns basic info + derived srid_txt and ranges_txt (same logic as get_sections_list_sql()).
    Params: (id_section,)
    """
    return """
        WITH r AS (
            SELECT
                b.ref_section::int4 AS id_section,
                STRING_AGG((b.pts_from::text || '-' || b.pts_to::text), ', ' ORDER BY b.pts_from, b.pts_to) AS ranges_txt
            FROM tab_section_geopts_binding b
            WHERE b.ref_section::int4 = %s
            GROUP BY b.ref_section::int4
        ),
        sj AS (
            SELECT
                x.ref_section::int4 AS id_section,
                COUNT(*)::int AS sj_nr
            FROM tabaid_sj_section x
            WHERE x.ref_section::int4 = %s
            GROUP BY x.ref_section::int4
        ),
        sr AS (
            SELECT
                b.ref_section::int4 AS id_section,
                CASE
                    WHEN COUNT(g.id_pts) = 0 THEN '—'
                    WHEN COUNT(DISTINCT ST_SRID(g.pts_geom)) = 1 THEN MIN(ST_SRID(g.pts_geom))::text
                    ELSE 'mixed'
                END AS srid_txt
            FROM tab_section_geopts_binding b
            LEFT JOIN tab_geopts g
              ON g.id_pts BETWEEN b.pts_from AND b.pts_to
            WHERE b.ref_section::int4 = %s
            GROUP BY b.ref_section::int4
        )
        SELECT
            s.id_section,
            s.section_type,
            s.description,
            COALESCE(sr.srid_txt, '—') AS srid_txt,
            COALESCE(r.ranges_txt, '—') AS ranges_txt,
            COALESCE(sj.sj_nr, 0) AS sj_nr
        FROM tab_section s
        LEFT JOIN r  ON r.id_section  = s.id_section
        LEFT JOIN sj ON sj.id_section = s.id_section
        LEFT JOIN sr ON sr.id_section = s.id_section
        WHERE s.id_section = %s;
    """


def report_sections_cards_sj_ids_sql():
    """Params: (id_section,)"""
    return """
        SELECT ref_sj
        FROM tabaid_sj_section
        WHERE ref_section = %s
        ORDER BY ref_sj;
    """


def report_sections_cards_media_ids_sql(kind: str):
    """
    Media ids bound directly to section.
    Params: (id_section,)
    """
    kind = (kind or "").strip().lower()

    if kind == "photos":
        return """
            SELECT ref_photo
            FROM tabaid_section_photos
            WHERE ref_section = %s
            ORDER BY ref_photo;
        """
    if kind == "drawings":
        return """
            SELECT ref_drawing
            FROM tabaid_section_drawings
            WHERE ref_section = %s
            ORDER BY ref_drawing;
        """
    if kind == "sketches":
        return """
            SELECT ref_sketch
            FROM tabaid_section_sketches
            WHERE ref_section = %s
            ORDER BY ref_sketch;
        """
    if kind == "photograms":
        return """
            SELECT ref_photogram
            FROM tabaid_section_photograms
            WHERE ref_section = %s
            ORDER BY ref_photogram;
        """
    return "SELECT NULL WHERE FALSE;"


###
# --- finds_table report SQL ---
###

def report_finds_list_all_sql():
    """
    List all finds for report/export.
    """
    return """
        SELECT
          id_find, ref_find_type, ref_sj, count, box,
          ref_polygon, ref_geopt,
          COALESCE(description,'') AS description,
          ARRAY(
            SELECT ref_photo FROM tabaid_finds_photos
            WHERE ref_find = f.id_find ORDER BY ref_photo
          ) AS photo_ids,
          ARRAY(
            SELECT ref_sketch FROM tabaid_finds_sketches
            WHERE ref_find = f.id_find ORDER BY ref_sketch
          ) AS sketch_ids
        FROM tab_finds f
        ORDER BY id_find DESC;
    """


###
# --- samples_table report SQLs --- for reporting of samples
###
def report_samples_list_all_sql():
    """
    List all samples for report/export.
    """
    return """
        SELECT
          id_sample, ref_sample_type, ref_sj,
          ref_polygon, ref_geopt,
          COALESCE(description,'') AS description,
          ARRAY(
            SELECT ref_photo FROM tabaid_samples_photos
            WHERE ref_sample = s.id_sample ORDER BY ref_photo
          ) AS photo_ids,
          ARRAY(
            SELECT ref_sketch FROM tabaid_samples_sketches
            WHERE ref_sample = s.id_sample ORDER BY ref_sketch
          ) AS sketch_ids
        FROM tab_samples s
        ORDER BY id_sample DESC;
    """


###
# --- geopts_table report SQL ---
###
def report_geopts_list_all_sql():
    return """
        SELECT
            id_pts,
            x, y, h,
            code,
            COALESCE(notes, '') AS notes
        FROM tab_geopts
        ORDER BY id_pts;
    """

###
# --- photos_table report SQL ---
###
def report_photos_table_list_all_sql():
    return """
        SELECT
            p.id_photo,
            p.photo_typ,
            p.datum,
            p.author,
            COALESCE(p.notes,'') AS notes,
            p.mime_type,
            p.file_size,
            p.checksum_sha256,
            p.shoot_datetime,
            p.gps_lat, p.gps_lon, p.gps_alt,
            p.exif_json,
            CASE
              WHEN p.photo_centroid IS NULL THEN NULL
              ELSE ST_AsText(ST_Force2D(p.photo_centroid))
            END AS photo_centroid_wkt,

            COALESCE((
                SELECT ARRAY_AGG(x.ref_sj ORDER BY x.ref_sj)
                FROM tabaid_photo_sj x
                WHERE x.ref_photo = p.id_photo
            ), ARRAY[]::int4[]) AS sj_ids,

            COALESCE((
                SELECT ARRAY_AGG(x.ref_section ORDER BY x.ref_section)
                FROM tabaid_section_photos x
                WHERE x.ref_photo = p.id_photo
            ), ARRAY[]::int4[]) AS section_ids,

            COALESCE((
                SELECT ARRAY_AGG(x.ref_polygon ORDER BY x.ref_polygon)
                FROM tabaid_polygon_photos x
                WHERE x.ref_photo = p.id_photo
            ), ARRAY[]::text[]) AS polygon_names,

            COALESCE((
                SELECT ARRAY_AGG(x.ref_find ORDER BY x.ref_find)
                FROM tabaid_finds_photos x
                WHERE x.ref_photo = p.id_photo
            ), ARRAY[]::int4[]) AS find_ids,

            COALESCE((
                SELECT ARRAY_AGG(x.ref_sample ORDER BY x.ref_sample)
                FROM tabaid_samples_photos x
                WHERE x.ref_photo = p.id_photo
            ), ARRAY[]::int4[]) AS sample_ids

        FROM tab_photos p
        ORDER BY p.id_photo;
    """

###
# SQL for photograms reporting
###

def report_photograms_table_list_all_sql():
    """
    One row per photogram with aggregated link targets + geopt ranges.
    """
    return """
        SELECT
            p.id_photogram,
            p.photogram_typ,
            p.datum,
            p.ref_sketch,
            COALESCE(p.notes,'') AS notes,
            p.mime_type,
            p.file_size,
            p.checksum_sha256,
            p.ref_photo_from,
            p.ref_photo_to,

            COALESCE((
                SELECT ARRAY_AGG(x.ref_sj ORDER BY x.ref_sj)
                FROM tabaid_photogram_sj x
                WHERE x.ref_photogram = p.id_photogram
            ), ARRAY[]::int4[]) AS sj_ids,

            COALESCE((
                SELECT ARRAY_AGG(x.ref_section ORDER BY x.ref_section)
                FROM tabaid_section_photograms x
                WHERE x.ref_photogram = p.id_photogram
            ), ARRAY[]::int4[]) AS section_ids,

            COALESCE((
                SELECT ARRAY_AGG(x.ref_polygon ORDER BY x.ref_polygon)
                FROM tabaid_polygon_photograms x
                WHERE x.ref_photogram = p.id_photogram
            ), ARRAY[]::text[]) AS polygon_names,

            COALESCE((
                SELECT ARRAY_AGG((g.ref_geopt_from::text || '-' || g.ref_geopt_to::text)
                                ORDER BY g.ref_geopt_from, g.ref_geopt_to)
                FROM tabaid_photogram_geopts g
                WHERE g.ref_photogram = p.id_photogram
            ), ARRAY[]::text[]) AS geopt_ranges

        FROM tab_photograms p
        ORDER BY p.id_photogram;
    """


###
# Reporting drawings SQl
###
def report_drawings_table_list_all_sql():
    """
    One row per drawing with aggregated link targets.
    """
    return """
        SELECT
            d.id_drawing,
            d.author,
            d.datum,
            COALESCE(d.notes,'') AS notes,
            d.file_size,
            d.checksum_sha256,

            COALESCE((
                SELECT ARRAY_AGG(x.ref_sj ORDER BY x.ref_sj)
                FROM tabaid_sj_drawings x
                WHERE x.ref_drawing = d.id_drawing
            ), ARRAY[]::int4[]) AS sj_ids,

            COALESCE((
                SELECT ARRAY_AGG(x.ref_section ORDER BY x.ref_section)
                FROM tabaid_section_drawings x
                WHERE x.ref_drawing = d.id_drawing
            ), ARRAY[]::int4[]) AS section_ids

        FROM tab_drawings d
        ORDER BY d.id_drawing;
    """

###
# reporting sketches SQL
###
def report_sketches_table_list_all_sql():
    """
    One row per sketch with aggregated link targets (finds/samples/polygons).
    """
    return """
        SELECT
            s.id_sketch,
            s.sketch_typ,
            s.author,
            s.datum,
            COALESCE(s.notes,'') AS notes,
            s.file_size,
            s.checksum_sha256,

            COALESCE((
                SELECT ARRAY_AGG(x.ref_find ORDER BY x.ref_find)
                FROM tabaid_finds_sketches x
                WHERE x.ref_sketch = s.id_sketch
            ), ARRAY[]::int4[]) AS find_ids,

            COALESCE((
                SELECT ARRAY_AGG(x.ref_sample ORDER BY x.ref_sample)
                FROM tabaid_samples_sketches x
                WHERE x.ref_sketch = s.id_sketch
            ), ARRAY[]::int4[]) AS sample_ids,

            COALESCE((
                SELECT ARRAY_AGG(x.ref_polygon ORDER BY x.ref_polygon)
                FROM tabaid_polygon_sketches x
                WHERE x.ref_sketch = s.id_sketch
            ), ARRAY[]::text[]) AS polygon_names

        FROM tab_sketches s
        ORDER BY s.id_sketch;
    """
# Common spatial representations. All identifiers below come from this whitelist.
SPATIAL_ENTITIES = {
    'polygon': ('tab_polygons', 'polygon_name', 'ref_polygon'),
    'su': ('tab_sj', 'id_sj', 'ref_sj'),
    'section': ('tab_section', 'id_section', 'ref_section'),
    'find': ('tab_finds', 'id_find', 'ref_find'),
    'sample': ('tab_samples', 'id_sample', 'ref_sample'),
    'photogram': ('tab_photograms', 'id_photogram', 'ref_photogram'),
    'drawing': ('tab_drawings', 'id_drawing', 'ref_drawing'),
}


def spatial_ready_sql():
    return "SELECT to_regclass('public.tab_entity_geometries') IS NOT NULL AS ready"


def spatial_entity_sql(kind):
    table, key, _ = SPATIAL_ENTITIES[kind]
    return f"SELECT {key} FROM {table} WHERE {key}::text=%s FOR UPDATE"


def spatial_summary_sql(kind):
    table, key, fk = SPATIAL_ENTITIES[kind]
    extra = ',e.has_world_file' if kind == 'photogram' else ''
    group = ',e.has_world_file' if kind == 'photogram' else ''
    return f"""SELECT e.{key}::text AS entity_id,
        COALESCE(array_agg(DISTINCT GeometryType(g.geom)) FILTER(WHERE g.geom IS NOT NULL),ARRAY[]::text[]) AS types,
        count(g.geom) AS count, count(g.id_geometry) FILTER(WHERE g.geom IS NULL) AS pending {extra}
        FROM {table} e LEFT JOIN tab_entity_geometries g ON g.{fk}=e.{key}
        GROUP BY e.{key} {group}"""


def spatial_geometries_sql(kind):
    fk = SPATIAL_ENTITIES[kind][2]
    return f"""SELECT g.*, GeometryType(geom) AS geometry_type, ST_SRID(geom) AS srid,
        ST_AsGeoJSON(CASE WHEN ST_SRID(geom)>0 THEN ST_Transform(geom,4326) END)::json AS preview,
        COALESCE((SELECT json_agg(b ORDER BY b.part_no,b.ring_no,b.point_order)
          FROM tab_geometry_geopts b WHERE b.ref_geometry=g.id_geometry),'[]'::json) AS points
        FROM tab_entity_geometries g WHERE {fk}::text=%s ORDER BY id_geometry"""


def spatial_points_sql():
    return """SELECT id_pts,code,notes,x,y,h FROM tab_geopts
        WHERE (id_pts::text ILIKE %s OR COALESCE(notes,'') ILIKE %s)
        AND (%s='' OR code::text=%s) ORDER BY id_pts LIMIT 100"""


def spatial_insert_sql(kind):
    fk = SPATIAL_ENTITIES[kind][2]
    return f"""INSERT INTO tab_entity_geometries({fk},geometry_role,is_proxy,notes,build_method,build_geometry_type)
        VALUES(%s,%s,%s,%s,%s,%s) RETURNING id_geometry"""


def spatial_lock_sql(kind):
    fk = SPATIAL_ENTITIES[kind][2]
    return f"SELECT * FROM tab_entity_geometries WHERE id_geometry=%s AND {fk}::text=%s FOR UPDATE"


def spatial_update_recipe_sql():
    return """UPDATE tab_entity_geometries SET geometry_role=%s,is_proxy=%s,notes=%s,
        build_method=%s,build_geometry_type=%s,legacy_point_ranges=NULL WHERE id_geometry=%s"""


def spatial_delete_points_sql():
    return 'DELETE FROM tab_geometry_geopts WHERE ref_geometry=%s'


def spatial_insert_point_sql():
    return 'INSERT INTO tab_geometry_geopts(ref_geometry,part_no,ring_no,point_order,ref_geopt) VALUES(%s,%s,%s,%s,%s)'


def spatial_build_sql():
    return 'SELECT public.build_entity_geometry(%s,%s)'


def spatial_delete_sql():
    return 'DELETE FROM tab_entity_geometries WHERE id_geometry=%s'


def spatial_bulk_sql(kind):
    fk = SPATIAL_ENTITIES[kind][2]
    return f"""SELECT id_geometry, {fk}::text AS entity_id,build_method,source_method,
        geom IS NOT NULL AS has_geometry FROM tab_entity_geometries WHERE {fk} IS NOT NULL
        AND (%s::text[] IS NULL OR {fk}::text=ANY(%s::text[])) ORDER BY id_geometry"""


def spatial_savepoint_sql(action):
    return {'start':'SAVEPOINT geometry_build','rollback':'ROLLBACK TO SAVEPOINT geometry_build',
            'release':'RELEASE SAVEPOINT geometry_build'}[action]


def spatial_features_sql(kind=None, web=True):
    clauses = ['geom IS NOT NULL']
    if kind:
        fk = SPATIAL_ENTITIES[kind][2]
        clauses.append(f'{fk} IS NOT NULL')
    clauses.append('(%s::text[] IS NULL OR COALESCE(ref_polygon,ref_sj::text,ref_section::text,ref_find::text,ref_sample::text,ref_photogram,ref_drawing)=ANY(%s::text[]))')
    geometry = 'ST_Transform(geom,4326)' if web else 'geom'
    if web:
        clauses.append('ST_SRID(geom)>0')
    return f"""SELECT id_geometry,CASE WHEN ref_polygon IS NOT NULL THEN 'polygon' WHEN ref_sj IS NOT NULL THEN 'su'
        WHEN ref_section IS NOT NULL THEN 'section' WHEN ref_find IS NOT NULL THEN 'find'
        WHEN ref_sample IS NOT NULL THEN 'sample' WHEN ref_photogram IS NOT NULL THEN 'photogram' ELSE 'drawing' END AS kind,
        COALESCE(ref_polygon,ref_sj::text,ref_section::text,ref_find::text,ref_sample::text,ref_photogram,ref_drawing) AS entity_id,
        geometry_role,source_method,is_proxy,ST_SRID(geom) AS srid,ST_AsGeoJSON({geometry})::json AS geometry
        FROM tab_entity_geometries WHERE {' AND '.join(clauses)} ORDER BY id_geometry"""


def spatial_measured_features_sql():
    return """SELECT 'geopt' AS kind,id_pts::text AS entity_id,code::text AS geometry_role,false AS is_proxy,
        ST_AsGeoJSON(ST_Transform(pts_geom,4326))::json AS geometry FROM tab_geopts WHERE pts_geom IS NOT NULL AND ST_SRID(pts_geom)>0
        UNION ALL SELECT 'photo',id_photo,'camera_location',false,
        ST_AsGeoJSON(ST_Transform(photo_centroid,4326))::json FROM tab_photos WHERE photo_centroid IS NOT NULL AND ST_SRID(photo_centroid)>0"""


def spatial_files_sql(kind, geometry=False):
    if geometry:
        return "SELECT f.* FROM tab_spatial_files f JOIN tabaid_geometry_files l ON l.ref_file=f.id_file WHERE l.ref_geometry=%s ORDER BY f.id_file"
    if kind == 'su':
        return 'SELECT f.* FROM tab_spatial_files f JOIN tabaid_sj_spatial_files l ON l.ref_file=f.id_file WHERE l.ref_sj=%s ORDER BY f.id_file'
    return "SELECT f.* FROM tab_spatial_files f JOIN tab_photograms p ON p.ref_world_file=f.id_file WHERE p.id_photogram=%s"


def spatial_file_insert_sql():
    return """INSERT INTO tab_spatial_files(file_kind,original_name,storage_key,mime_type,file_size,checksum_sha256,
        source_software,source_software_version,notes) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id_file"""


def spatial_file_link_sql(geometry=False, remove=False):
    table, fk = ('tabaid_geometry_files','ref_geometry') if geometry else ('tabaid_sj_spatial_files','ref_sj')
    if remove:
        return f'DELETE FROM {table} WHERE {fk}=%s AND ref_file=%s'
    return f'INSERT INTO {table}({fk},ref_file) VALUES(%s,%s) ON CONFLICT DO NOTHING'


def spatial_file_sql():
    return 'SELECT * FROM tab_spatial_files WHERE id_file=%s'


def spatial_world_update_sql():
    return 'UPDATE tab_photograms SET ref_world_file=%s WHERE id_photogram=%s'


def spatial_prj_sql():
    return 'SELECT srtext FROM spatial_ref_sys WHERE srid=%s'


def spatial_polygon_import_sql(side):
    if side not in {'top','bottom'}:
        raise ValueError('Invalid polygon side.')
    return f"""INSERT INTO tab_entity_geometries(ref_polygon,geometry_role,is_proxy,build_method,build_geometry_type,legacy_point_ranges)
        SELECT %s,%s,false,'ordered_polygon','Polygon',
        jsonb_agg(jsonb_build_object('from',pts_from,'to',pts_to) ORDER BY pts_from,pts_to)
        FROM tab_polygon_geopts_binding_{side} WHERE ref_polygon=%s
        ON CONFLICT (ref_polygon,geometry_role) WHERE ref_polygon IS NOT NULL
        DO UPDATE SET build_method=EXCLUDED.build_method,build_geometry_type=EXCLUDED.build_geometry_type,
        legacy_point_ranges=EXCLUDED.legacy_point_ranges RETURNING id_geometry"""
