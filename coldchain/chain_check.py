"""Read-only checks that the server's chain settings fit the deployed sealing contract (UC008).

Run by `python manage.py check_chain` after deploying (contracts/README.md step 5). It sends no
transaction and never prints the sealer key, only the address the key belongs to (REQ_NF05).
"""

from dataclasses import dataclass

from web3 import Web3

from .chain import SealContract

# Gas for one sealDay on the Sepolia deployment: estimated at 131,762 on 26/12/2026
# (contracts/README.md), rounded up. The seal job itself uses the node's estimate each time.
SEAL_GAS = 135_000
# Warn when the sealer can pay for fewer than this many daily seals (about a month).
LOW_SEALS = 30


@dataclass
class Check:
    ok: bool
    text: str
    warning: bool = False  # a problem that doesn't stop sealing yet


def check_contract(sc: SealContract, expected_chain_id: int | None) -> list[Check]:
    w3, c, results = sc.w3, sc.contract, []

    chain_id = w3.eth.chain_id
    results.append(Check(expected_chain_id in (None, chain_id),
                         f"RPC network has chain ID {chain_id} (CHAIN_ID is {expected_chain_id})"))

    if not w3.eth.get_code(sc.address):
        results.append(Check(False, f"no contract at {sc.address} on this network: check SEAL_CONTRACT_ADDRESS"))
        return results
    try:
        role = c.functions.SEALER_ROLE().call()
        c.functions.rootOf(20000101).call()
    except Exception:  # noqa: BLE001 - any failure here means it isn't ImmutalSeal
        results.append(Check(False, f"the contract at {sc.address} isn't ImmutalSeal (no SEALER_ROLE or rootOf)"))
        return results
    results.append(Check(True, f"ImmutalSeal found at {sc.address}"))

    sealer = sc._sealer
    if sealer is None:
        results.append(Check(False, "SEALER_PRIVATE_KEY isn't set, so this server can verify but not seal"))
        return results
    results.append(Check(True, f"sealer key belongs to {sealer.address}"))
    has_role = c.functions.hasRole(role, sealer.address).call()
    results.append(Check(has_role, "sealer wallet has SEALER_ROLE" if has_role else
                         "sealer wallet doesn't have SEALER_ROLE: wrong key, or the role went to another address"))
    admin_role = c.functions.DEFAULT_ADMIN_ROLE().call()
    if c.functions.hasRole(admin_role, sealer.address).call():
        results.append(Check(False, "the sealer wallet is also the admin: use a separate admin wallet (REQ_NF05)",
                             warning=True))
    # The balance in seals at today's gas price, since Sepolia's price moves a lot.
    balance = w3.eth.get_balance(sealer.address)
    seal_cost = SEAL_GAS * w3.eth.gas_price
    seals = balance // seal_cost if seal_cost else LOW_SEALS
    text = (f"sealer balance {Web3.from_wei(balance, 'ether'):.4f} ETH, "
            f"about {seals} seals at the current gas price")
    if seals < 1:
        results.append(Check(False, text + ": not enough for one seal, top it up from a Sepolia faucet"))
    elif seals < LOW_SEALS:
        results.append(Check(False, text + ": top it up from a Sepolia faucet soon", warning=True))
    else:
        results.append(Check(True, text))
    return results
