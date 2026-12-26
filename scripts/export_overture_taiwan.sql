-- Extract Taiwan food & drink places from the latest Overture Maps release
-- directly via S3 HTTP range requests (no full multi-GB download required).
-- Note: `latest_release` is injected by the workflow from https://stac.overturemaps.org/catalog.json
-- or passed via `-c "SET VARIABLE latest_release = '...';"` when running locally.

INSTALL spatial;
INSTALL httpfs;
LOAD spatial;
LOAD httpfs;

SET s3_region = 'us-west-2';

COPY (
    WITH filtered AS (
        SELECT
            id,
            trim(names.primary) AS name,
            coalesce(categories.primary, '') AS category,
            coalesce(taxonomy.primary, '') AS taxonomy,
            round(ST_Y(geometry), 6) AS lat,
            round(ST_X(geometry), 6) AS lng,
            round(coalesce(confidence, 0.0), 3) AS confidence,
            coalesce(addresses[1].freeform, '') AS address,
            coalesce(addresses[1].locality, '') AS city,
            coalesce(phones[1], '') AS phone,
            coalesce(websites[1], '') AS website
        FROM read_parquet(
            's3://overturemaps-us-west-2/release/' || getvariable('latest_release') || '/theme=places/type=place/*',
            filename = true,
            hive_partitioning = 1
        )
        WHERE
            -- Taiwan bounding box (main island + Penghu)
            bbox.xmin BETWEEN 119.3 AND 122.1
            AND bbox.ymin BETWEEN 21.8 AND 25.4
            AND names.primary IS NOT NULL
            AND length(trim(names.primary)) > 0
            AND coalesce(confidence, 0.0) >= 0.45
            AND (
                -- Keep food & drink venues
                coalesce(categories.primary, '') ILIKE '%restaurant%'
                OR coalesce(categories.primary, '') ILIKE '%cafe%'
                OR coalesce(categories.primary, '') ILIKE '%coffee%'
                OR coalesce(categories.primary, '') ILIKE '%bakery%'
                OR coalesce(categories.primary, '') ILIKE '%tea%'
                OR coalesce(categories.primary, '') ILIKE '%bubble%'
                OR coalesce(categories.primary, '') ILIKE '%dessert%'
                OR coalesce(categories.primary, '') ILIKE '%ice_cream%'
                OR coalesce(categories.primary, '') ILIKE '%bistro%'
                OR coalesce(categories.primary, '') ILIKE '%fast_food%'
                OR coalesce(categories.primary, '') ILIKE '%food_court%'
                OR coalesce(categories.primary, '') ILIKE '%food_stand%'
                OR coalesce(categories.primary, '') ILIKE '%breakfast%'
                OR coalesce(categories.primary, '') ILIKE '%brunch%'
                OR coalesce(categories.primary, '') ILIKE '%ramen%'
                OR coalesce(categories.primary, '') ILIKE '%noodle%'
                OR coalesce(categories.primary, '') ILIKE '%sushi%'
                OR coalesce(categories.primary, '') ILIKE '%izakaya%'
                OR coalesce(categories.primary, '') ILIKE '%bar%'
                OR coalesce(categories.primary, '') ILIKE '%pub%'
                OR coalesce(categories.primary, '') ILIKE '%pizza%'
                OR coalesce(categories.primary, '') ILIKE '%burger%'
                OR coalesce(categories.primary, '') ILIKE '%steak%'
                OR coalesce(categories.primary, '') ILIKE '%hotpot%'
                OR coalesce(categories.primary, '') ILIKE '%bbq%'
                OR coalesce(categories.primary, '') ILIKE '%barbecue%'
                OR coalesce(categories.primary, '') ILIKE '%diner%'
                OR coalesce(categories.primary, '') ILIKE '%snack%'
                OR coalesce(categories.primary, '') ILIKE '%juice%'
                OR coalesce(categories.primary, '') ILIKE '%sandwich%'
                OR coalesce(taxonomy.primary, '') ILIKE '%eat_and_drink%'
                OR coalesce(taxonomy.primary, '') ILIKE '%restaurant%'
                OR coalesce(taxonomy.primary, '') ILIKE '%cafe%'
            )
    )
    SELECT * FROM filtered
    ORDER BY lat, lng
) TO 'out/overture_taiwan_food.jsonl' (FORMAT JSON, ARRAY false);
