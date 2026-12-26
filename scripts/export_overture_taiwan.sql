-- Extract Taiwan food & drink places from the latest Overture Maps release
-- directly via S3 HTTP range requests (no full multi-GB download required).
-- Note: `latest_release` is injected by the workflow from the Overture S3 bucket
-- or passed via `-c "SET VARIABLE latest_release = '...';"` when running locally.

INSTALL spatial;
INSTALL httpfs;
LOAD spatial;
LOAD httpfs;

CREATE OR REPLACE SECRET (
    TYPE s3,
    REGION 'us-west-2'
);

COPY (
    WITH filtered AS (
        SELECT
            id,
            trim(names.primary) AS name,
            coalesce(basic_category, '') AS category,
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
            AND NOT (
                coalesce(basic_category, '') ILIKE '%bed_and_breakfast%'
                OR coalesce(basic_category, '') ILIKE '%hotel%'
                OR coalesce(basic_category, '') ILIKE '%motel%'
                OR coalesce(basic_category, '') ILIKE '%hostel%'
                OR coalesce(basic_category, '') ILIKE '%lodging%'
                OR coalesce(basic_category, '') ILIKE '%resort%'
                OR coalesce(basic_category, '') ILIKE '%campground%'
                OR coalesce(basic_category, '') ILIKE '%guesthouse%'
                OR coalesce(basic_category, '') ILIKE '%public_plaza%'
                OR coalesce(basic_category, '') ILIKE '%public_utility%'
                OR coalesce(basic_category, '') ILIKE '%wholesaler%'
                OR coalesce(taxonomy.primary, '') ILIKE '%bed_and_breakfast%'
                OR coalesce(taxonomy.primary, '') ILIKE '%hotel%'
                OR coalesce(taxonomy.primary, '') ILIKE '%motel%'
                OR coalesce(taxonomy.primary, '') ILIKE '%hostel%'
                OR coalesce(taxonomy.primary, '') ILIKE '%lodging%'
                OR coalesce(taxonomy.primary, '') ILIKE '%resort%'
                OR coalesce(taxonomy.primary, '') ILIKE '%campground%'
                OR coalesce(taxonomy.primary, '') ILIKE '%guesthouse%'
            )
            AND (
                coalesce(basic_category, '') ILIKE '%restaurant%'
                OR coalesce(basic_category, '') ILIKE '%cafe%'
                OR coalesce(basic_category, '') ILIKE '%coffee%'
                OR coalesce(basic_category, '') ILIKE '%bakery%'
                OR coalesce(basic_category, '') ILIKE '%tea%'
                OR coalesce(basic_category, '') ILIKE '%dessert%'
                OR coalesce(basic_category, '') ILIKE '%ice_cream%'
                OR coalesce(basic_category, '') ILIKE '%fast_food%'
                OR coalesce(basic_category, '') ILIKE '%food%'
                OR coalesce(basic_category, '') ILIKE '%bar%'
                OR coalesce(basic_category, '') ILIKE '%pub%'
                OR coalesce(basic_category, '') ILIKE '%snack%'
                OR coalesce(basic_category, '') ILIKE '%drink%'
                OR coalesce(taxonomy.primary, '') ILIKE '%restaurant%'
                OR coalesce(taxonomy.primary, '') ILIKE '%cafe%'
                OR coalesce(taxonomy.primary, '') ILIKE '%coffee%'
                OR coalesce(taxonomy.primary, '') ILIKE '%bakery%'
                OR coalesce(taxonomy.primary, '') ILIKE '%tea%'
                OR coalesce(taxonomy.primary, '') ILIKE '%bubble%'
                OR coalesce(taxonomy.primary, '') ILIKE '%dessert%'
                OR coalesce(taxonomy.primary, '') ILIKE '%ice_cream%'
                OR coalesce(taxonomy.primary, '') ILIKE '%bistro%'
                OR coalesce(taxonomy.primary, '') ILIKE '%fast_food%'
                OR coalesce(taxonomy.primary, '') ILIKE '%food_court%'
                OR coalesce(taxonomy.primary, '') ILIKE '%food_stand%'
                OR coalesce(taxonomy.primary, '') ILIKE '%breakfast%'
                OR coalesce(taxonomy.primary, '') ILIKE '%brunch%'
                OR coalesce(taxonomy.primary, '') ILIKE '%ramen%'
                OR coalesce(taxonomy.primary, '') ILIKE '%noodle%'
                OR coalesce(taxonomy.primary, '') ILIKE '%sushi%'
                OR coalesce(taxonomy.primary, '') ILIKE '%izakaya%'
                OR coalesce(taxonomy.primary, '') ILIKE '%bar%'
                OR coalesce(taxonomy.primary, '') ILIKE '%pub%'
                OR coalesce(taxonomy.primary, '') ILIKE '%pizza%'
                OR coalesce(taxonomy.primary, '') ILIKE '%burger%'
                OR coalesce(taxonomy.primary, '') ILIKE '%steak%'
                OR coalesce(taxonomy.primary, '') ILIKE '%hotpot%'
                OR coalesce(taxonomy.primary, '') ILIKE '%bbq%'
                OR coalesce(taxonomy.primary, '') ILIKE '%barbecue%'
                OR coalesce(taxonomy.primary, '') ILIKE '%diner%'
                OR coalesce(taxonomy.primary, '') ILIKE '%snack%'
                OR coalesce(taxonomy.primary, '') ILIKE '%juice%'
                OR coalesce(taxonomy.primary, '') ILIKE '%sandwich%'
                OR coalesce(taxonomy.primary, '') ILIKE '%eat_and_drink%'
            )
    )
    SELECT * FROM filtered
    ORDER BY lat, lng
) TO 'out/overture_taiwan_food.jsonl' (FORMAT JSON, ARRAY false);
