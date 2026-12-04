"""Run only against a controlled book with exactly one available copy."""
import argparse
import asyncio
import os
import sys
from uuid import uuid4

import httpx


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default=os.getenv("BOOKRENT_BASE_URL", "http://127.0.0.1:8000"))
    parser.add_argument("--user-a-email", default=os.getenv("BOOKRENT_USER_A_EMAIL"))
    parser.add_argument("--user-a-password", default=os.getenv("BOOKRENT_USER_A_PASSWORD"))
    parser.add_argument("--user-b-email", default=os.getenv("BOOKRENT_USER_B_EMAIL"))
    parser.add_argument("--user-b-password", default=os.getenv("BOOKRENT_USER_B_PASSWORD"))
    parser.add_argument("--book-id", type=int, default=os.getenv("BOOKRENT_BOOK_ID"))
    args = parser.parse_args()
    if not all((args.user_a_email, args.user_a_password, args.user_b_email, args.user_b_password, args.book_id)):
        parser.error("Provide both users' emails and passwords and a book ID via arguments or BOOKRENT_* environment variables.")
    if args.user_a_email.casefold() == args.user_b_email.casefold():
        parser.error("The two users must be different accounts.")
    return args


async def main(args):
    async with httpx.AsyncClient(base_url=args.base_url, timeout=15) as client:
        try:
            book = await client.get(f"/books/{args.book_id}")
            book.raise_for_status()
            copies = book.json().get("availableCopies")
            if copies != 1:
                print(f"FAIL: book must have exactly one available copy; found {copies}.")
                return 1
            tokens = []
            for label, email, password in (("A", args.user_a_email, args.user_a_password),
                                            ("B", args.user_b_email, args.user_b_password)):
                response = await client.post("/auth/login", json={"email": email, "password": password})
                if response.status_code != 200 or not response.json().get("access_token"):
                    print(f"FAIL: login for user {label} returned {response.status_code}; check credentials and email verification.")
                    return 1
                tokens.append(response.json()["access_token"])
            run_id = uuid4().hex
            async def rent(label, token):
                return await client.post(
                    f"/books/{args.book_id}/rentals",
                    headers={"Authorization": f"Bearer {token}", "Idempotency-Key": f"concurrency-demo-user-{label}-{run_id}"},
                    json={"rentalPeriodDays": 30},
                )
            responses = await asyncio.gather(rent("a", tokens[0]), rent("b", tokens[1]))
            for label, response in zip(("A", "B"), responses):
                print(f"User {label}: {response.status_code} {response.text}")
            if sorted(response.status_code for response in responses) == [201, 409]:
                print("PASS: only one user rented the last available copy.")
                return 0
            print("FAIL: expected one 201 and one 409; inspect the responses and test setup.")
            return 1
        except (httpx.HTTPError, ValueError, KeyError) as error:
            print(f"FAIL: could not complete the demo: {type(error).__name__}.")
            return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main(arguments())))
