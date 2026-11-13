BEGIN;
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'maxxie_web') THEN
        CREATE ROLE maxxie_web LOGIN;
    END IF;
END
$$;
CREATE OR REPLACE VIEW public.web_catalogue AS
    SELECT f.id, f.title, f.search_title, c.channel_id, c.message_id,
           substring(m.data::jsonb->>'poster_file' from '/([0-9]+-[a-f0-9]{16}[.]jpg)$') AS poster
    FROM public.films AS f
    JOIN public.channel_films AS c ON c.film_id = f.id
    LEFT JOIN public.film_metadata AS m ON m.film_id = f.id;
GRANT SELECT ON public.web_catalogue TO maxxie_web;
COMMIT;
