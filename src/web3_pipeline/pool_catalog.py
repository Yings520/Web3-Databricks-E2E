from collections.abc import Iterable, Iterator
from itertools import batched
from typing import cast

from web3 import Web3

RPC_URL = "https://ethereum-rpc.publicnode.com"
FACTORY = "0x1F98431c8aD98523631AE4a59f267346ea31F984"
MULTICALL = Web3.to_checksum_address("0xcA11bde05977b3631167028862bE2a173976CA11")


def encode_call(
    w3: Web3, signature: str, types: Iterable[str] = (), values: Iterable[object] = ()
) -> bytes:
    selector = Web3.keccak(text=signature)[:4]
    return selector + w3.codec.encode(types, values)


def read_contracts(w3: Web3, calls: Iterable[tuple[str, bytes]]) -> Iterator[bytes]:
    for group in batched(calls, 60):
        inputs = [(address, True, data) for address, data in group]

        payload = encode_call(
            w3,
            "aggregate3((address,bool,bytes)[])",
            ["(address,bool,bytes)[]"],
            [inputs],
        )
        response = w3.eth.call({"to": MULTICALL, "data": payload})
        (results,) = cast(tuple[tuple[tuple[bool, bytes], ...]], w3.codec.decode(["(bool,bytes)[]"], response))

        for success, data in results:
            yield data if success else b""


def read_address(data: bytes) -> str | None:
    if len(data) == 32 and data[:12] == bytes(12):
        return "0x" + data[12:].hex()
    return None


def read_uint(data: bytes, bits: int) -> int | None:
    if len(data) == 32:
        value = int.from_bytes(data, "big")
        if value < 1 << bits:
            return value
    return None


def discover_pools(
    addresses: list[str],
) -> list[tuple[int, str, str, str, int, int | None, int | None]]:
    w3 = Web3(Web3.HTTPProvider(RPC_URL, request_kwargs={"timeout": 30}))
    fields = [encode_call(w3, name) for name in ("token0()", "token1()", "fee()")]
    calls = ((address, field) for address in addresses for field in fields)
    results = batched(read_contracts(w3, calls), 3)
    candidates: list[tuple[str, str, str, int]] = []

    for pool, (raw_token0, raw_token1, raw_fee) in zip(addresses, results, strict=True):
        token0 = read_address(raw_token0)
        token1 = read_address(raw_token1)
        fee = read_uint(raw_fee, 24)

        if token0 is not None and token1 is not None and fee is not None:
            candidates.append((pool, token0, token1, fee))

    factory_calls = (
        (
            FACTORY,
            encode_call(
                w3,
                "getPool(address,address,uint24)",
                ["address", "address", "uint24"],
                [token0, token1, fee],
            ),
        )
        for _, token0, token1, fee in candidates
    )

    verified_pools = [
        candidate
        for candidate, result in zip(candidates, read_contracts(w3, factory_calls), strict=True)
        if candidate[0].lower() == read_address(result)
    ]

    tokens = sorted({token for _, token0, token1, _ in verified_pools for token in (token0, token1)})

    decimal_call = encode_call(w3, "decimals()")

    decimal_results = read_contracts(w3, ((token, decimal_call) for token in tokens))
    decimals = {token: read_uint(result, 8) for token, result in zip(tokens, decimal_results, strict=True)}

    # This tuple  order matches dim_pool.sql
    return [
        (1, pool, token0, token1, fee, decimals[token0], decimals[token1])
        for pool, token0, token1, fee in verified_pools
    ]
