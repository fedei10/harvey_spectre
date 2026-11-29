
import argparse
import asyncio

from app.core.data_config import ElasticsearchSettings

from app.infrastructure.elasticsearch.client import (
    create_elasticsearch_client,
)

from app.infrastructure.elasticsearch.index import (
    INDEX_MAPPINGS,
    create_legal_index,
)


async def main(apply: bool = False):

    settings = ElasticsearchSettings()

    index_name = settings.ELASTICSEARCH_INDEX

    client = create_elasticsearch_client()

    try:

        print(f"Index: {index_name}")
        print(f"Mode: {'APPLY' if apply else 'DRY RUN'}")

        exists = await client.indices.exists(
            index=index_name
        )

        if not exists:

            print("Index does not exist.")

            if apply:

                await create_legal_index(client)

                print("Index created successfully.")

            else:

                print("Action required: create index.")

            return

        response = await client.indices.get_mapping(
            index=index_name
        )

        if index_name not in response:

            raise RuntimeError(
                "Expected a concrete index name."
            )

        current_mapping = response[index_name]["mappings"]

        if current_mapping.get("dynamic") != "strict":

            raise RuntimeError(
                "Unexpected dynamic mapping configuration."
            )

        current_fields = current_mapping.get(
            "properties",
            {},
        )

        desired_fields = INDEX_MAPPINGS["properties"]

        missing_fields = {

            name: definition

            for name, definition in desired_fields.items()

            if name not in current_fields

        }

        conflicting_fields = [

            name

            for name in desired_fields.keys()
            & current_fields.keys()

            if desired_fields[name] != current_fields[name]

        ]

        unexpected_fields = (
            current_fields.keys() - desired_fields.keys()
        )

        print(f"\nCurrent fields: {len(current_fields)}")
        print(f"Desired fields: {len(desired_fields)}")

        print(f"Missing fields: {len(missing_fields)}")
        print(f"Conflicting fields: {len(conflicting_fields)}")
        print(f"Unexpected fields: {len(unexpected_fields)}")

        count = await client.count(index=index_name)

        print(f"Existing documents: {count['count']:,}")

        if conflicting_fields or unexpected_fields:

            print("\nMapping drift detected:")

            for name in sorted(conflicting_fields):

                print(f"\nConflict: {name}")
                print("Current:", current_fields[name])
                print("Desired:", desired_fields[name])

            for name in sorted(unexpected_fields):

                print(f"Unexpected field: {name}")

            raise RuntimeError(
                "Synchronization aborted. "
                "Manual investigation required."
            )

        if not missing_fields:

            print("\nMapping is already synchronized.")

            return

        print("\nFields to add:")

        for name in sorted(missing_fields):

            print(f"  + {name}")

        if not apply:

            print("\nDry run completed. No changes made.")

            return

        result = await client.indices.put_mapping(

            index=index_name,

            properties=missing_fields,

        )

        if not result["acknowledged"]:

            raise RuntimeError(
                "Mapping update was not acknowledged."
            )

        print("\nMapping updated successfully.")

    finally:

        await client.close()


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--apply",
        action="store_true",
        help="Apply mapping changes to Elasticsearch",
    )

    args = parser.parse_args()

    asyncio.run(main(apply=args.apply))
