# Sealing contract (UC008)

`src/ImmutalSeal.sol` stores one Merkle root per Malaysia date on Ethereum Sepolia. It follows
SRS v1.0 Table 7 exactly:

| Function or event | Who | What it does |
|---|---|---|
| `sealDay(uint32 day, bytes32 root)` | `SEALER_ROLE` only | Stores the day's root. Reverts with `Date already sealed` if the day has a root, `Root is zero` for a zero root, and OpenZeppelin's `AccessControlUnauthorizedAccount` for any other wallet. Emits `DaySealed`. |
| `rootOf(uint32 day) returns (bytes32)` | Anyone, read-only | The stored root, or zero if the day is not sealed. |
| `DaySealed(uint32 day, bytes32 root, address sealer)` | Event | One per seal, for Sepolia Etherscan. |
| `grantRole`, `revokeRole` | `DEFAULT_ADMIN_ROLE` | Give or remove the sealer role, for example when the server wallet is replaced. |

`day` is the Malaysia date as the number `YYYYMMDD`, for example `20270301`. A stored root can
never be changed or removed, and there is no upgrade path: a fix means a new contract at a new
address, which is why every `Seal` row stores its `contract_address`.

## Test before deploying

```bash
cd contracts
npm install
npm run compile
pip install -r requirements-dev.txt
python -m unittest discover -s test
```

`npm run compile` uses the pinned solc 0.8.39 and OpenZeppelin Contracts 5.6.1, and writes
`abi/ImmutalSeal.json` (committed; the Django sealing job reads it) and `build/` (ignored). The
11 tests run on an in-memory chain and cover REQ_F302, REQ_F304 and both steps of TC008.3.

## Deploy to Sepolia with Remix and MetaMask

This follows the tools in SRS section 2.5 and the STP: Remix IDE, MetaMask, Alchemy and Sepolia
Etherscan. Do it on your own computer. No private key ever goes in this repo or in chat.

### 1. Prepare two wallets
In MetaMask, switch to the Sepolia test network and use two accounts:

- **Admin wallet** (team, stays in MetaMask): gets `DEFAULT_ADMIN_ROLE`. It deploys the contract
  and can replace the sealer later.
- **Sealer wallet** (server): a fresh account used only for sealing. Its private key will live
  only in the server's environment (REQ_NF05). It must not be the admin wallet.

Fund both with free Sepolia ETH from a public faucet (for example the Google Cloud Web3 faucet or
the Alchemy Sepolia faucet). The admin needs enough for one deployment (2,808,146 gas on Sepolia);
the sealer needs enough for daily seals (about 132,000 gas each, so about 4 million gas a month).
`check_chain` says how many seals the sealer can pay for at the current gas price.

### 2. Compile in Remix
1. Open https://remix.ethereum.org and create `ImmutalSeal.sol`. Paste the contents of
   `src/ImmutalSeal.sol`.
2. Optional, to build with exactly the tested library: change the import to
   `@openzeppelin/contracts@5.6.1/access/AccessControl.sol`.
3. In **Solidity compiler**, choose compiler `0.8.39`, open **Advanced configurations**, tick
   **Enable optimization** with `200` runs and set **EVM version** to `cancun`. These match
   `scripts/compile.mjs`.
4. Select **Compile ImmutalSeal.sol**. It must finish without errors.

### 3. Deploy
1. In **Deploy & run transactions**, set **Environment** to **Injected Provider - MetaMask**.
   Check that Remix shows `Sepolia (11155111)` and the **admin** account.
2. Choose contract `ImmutalSeal`, then fill the constructor: `admin` = admin wallet address,
   `sealer` = sealer wallet address.
3. Select **Deploy** and confirm in MetaMask.
4. Write down the contract address, the deployment transaction hash and its block number. They
   go in the seal settings, the report and the certificate (REQ_F406).

### 4. Publish the source on Sepolia Etherscan
Use Remix's **Contract Verification** plugin (enable it in the Plugin manager) with an Etherscan
API key, select Sepolia and the deployed address, and verify. Sourcify can be ticked too. Once
verified, anyone can read the code on Etherscan and see it has no way to overwrite a root.

### 5. Check it without sealing a real date
Every root is permanent, so do not send a test seal for a date that real records will use.

- In Remix's deployed-contract panel, `rootOf(20270301)` returns zero.
- `hasRole(SEALER_ROLE, <sealer>)` is `true`, and `hasRole(SEALER_ROLE, <admin>)` is `false`.
  `SEALER_ROLE` returns `0xf532a757…`, the keccak-256 hash of `SEALER_ROLE`.
- From the admin account, `sealDay(20270308, <any 32 bytes>)`: Remix's gas estimate warns that
  the transaction will fail. Cancel it in MetaMask. This previews TC008.3 step 1 for free.

The full TC008.3 runs after the first real seal, as the STP describes.

### 6. Check the server's settings
Once the settings below are in the server's `.env`, run:

```
python manage.py check_chain
```

It reads the chain only (no transaction, no gas, never prints the key) and checks that the RPC is
Sepolia, the address holds ImmutalSeal, the key's wallet has `SEALER_ROLE`, isn't the admin, and
can pay for at least one seal. It warns when the balance covers fewer than 30 seals (about a
month). It ends with "Ready to seal." or names what to fix.

## Current deployment (Sepolia)

Deployed on 2026-12-26 from commit `40d648b` with the settings in step 2 and the import pinned to
OpenZeppelin Contracts 5.6.1.

| Item | Value |
|---|---|
| Contract address | [`0x1FD9B4f2E5759C820514889f9C90EE524240eD22`](https://sepolia.etherscan.io/address/0x1FD9B4f2E5759C820514889f9C90EE524240eD22) |
| Deployment transaction | [`0xc67a208f09ac726aba4589a8a1f464251cfbcf8cdda9f09d91984a651dae0ed2`](https://sepolia.etherscan.io/tx/0xc67a208f09ac726aba4589a8a1f464251cfbcf8cdda9f09d91984a651dae0ed2) |
| Block number | `12414985` |
| Admin (`DEFAULT_ADMIN_ROLE`) | `0xfb89ae0e02292e909a66d0da811f12630b1789ee` |
| Sealer (`SEALER_ROLE`) | `0xfcBe014f5d94C417CC0a2d94D9aCf3A1e9c637A7` |
| Source verified | Sourcify and Blockscout, through Remix |
| Gas | Deployment used 2,808,146. One `sealDay` was estimated at 131,762 (not sent). |
| Bytecode check | 2026-12-26: the deployment's creation code equals `build/ImmutalSeal.json` apart from the compiler's metadata hash (Remix's file path), compiler 0.8.39; constructor args are the admin and sealer above |

The gas is higher than on the in-memory test chain (about 442,000 and 49,000) because Sepolia now
charges much more for creating new state. On 26/12/2026 a transfer to an existing account was
estimated at 21,000 gas, but to a new account at 207,391. A seal stores one new root, so it costs
more; the code is the same. Gas prices on Sepolia were tiny that day, so 0.03 ETH covers many seals.

## Settings for the sealing job

The daily seal (`coldchain/sealing.py`, `python manage.py seal_day`) reads these from the
server's environment. Put them in the server's `.env`, never in the repo:

| Setting | Value |
|---|---|
| `SEPOLIA_RPC_URL` | Alchemy Sepolia HTTPS endpoint (DE-1) |
| `SEAL_CONTRACT_ADDRESS` | The address from step 3 |
| `SEALER_PRIVATE_KEY` | The sealer wallet's key (REQ_NF05). MetaMask: account details, Show private key |
| `CHAIN_ID` | Optional, default `11155111` (Sepolia) |
| `SEAL_RETRIES`, `SEAL_RETRY_DELAY_SECONDS` | Optional, default 3 and 600 (REQ_F303) |
| `EXPLORER_TX_URL` | Already in `core/settings.py`, defaults to Sepolia Etherscan |
