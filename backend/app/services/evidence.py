import hashlib
import json

from datetime import datetime, timezone
from pathlib import Path

from web3 import Web3
from web3.exceptions import TimeExhausted

from app.core.config import settings


ABI_PATH = Path(__file__).resolve().parent / "justice_evidence_abi.json"
SEPOLIA_CHAIN_ID = 11155111


# SHA-256 FINGERPRINT

def sha256_file(path):
    digest = hashlib.sha256()

    with open(path, "rb") as file:
        for chunk in iter(
            lambda: file.read(1024 * 1024), b""
        ):
            digest.update(chunk)

    return digest.hexdigest()


# BLOCKCHAIN CONNECTION

def _contract():
    if not ABI_PATH.is_file():
        raise FileNotFoundError(
            "Evidence contract ABI is missing."
        )

    abi = json.loads(
        ABI_PATH.read_text(encoding="utf-8")
    )

    if not isinstance(abi, list) or not abi:
        raise ValueError(
            "Evidence contract ABI is invalid."
        )

    if not settings.evidence_contract_address:
        raise ValueError(
            "Evidence contract address is not configured."
        )

    w3 = Web3(
        Web3.HTTPProvider(
            settings.blockchain_rpc_url,
            request_kwargs={"timeout": 20},
        )
    )

    if not w3.is_connected():
        raise ConnectionError(
            "Cannot connect to blockchain RPC."
        )

    if w3.eth.chain_id != SEPOLIA_CHAIN_ID:
        raise ValueError(
            "Blockchain must be connected to Sepolia."
        )

    address = Web3.to_checksum_address(
        settings.evidence_contract_address
    )

    if not w3.eth.get_code(address):
        raise ValueError(
            "Evidence contract was not found."
        )

    contract = w3.eth.contract(
        address=address,
        abi=abi,
    )

    return w3, contract


# VALIDATE FINGERPRINT

def _document_hash(file_hash):
    if (
        not isinstance(file_hash, str)
        or len(file_hash) != 64
    ):
        raise ValueError(
            "Invalid SHA-256 fingerprint."
        )

    value = bytes.fromhex(file_hash)

    if len(value) != 32 or value == bytes(32):
        raise ValueError(
            "Invalid SHA-256 fingerprint."
        )

    return value


# FIND ORIGINAL REGISTRATION TRANSACTION

def _find_registration_transaction(
    w3,
    contract,
    document_hash,
):
    try:
        timestamp = contract.functions.registeredAt(
            document_hash
        ).call()

        if timestamp:
            low = 0
            high = w3.eth.block_number

            while low < high:
                mid = (low + high) // 2
                block = w3.eth.get_block(mid)

                if block["timestamp"] < timestamp:
                    low = mid + 1
                else:
                    high = mid

            block = w3.eth.get_block(low)

            if block["timestamp"] == timestamp:
                entries = (
                    contract.events
                    .EvidenceRegistered()
                    .get_logs(
                        from_block=low,
                        to_block=low,
                        argument_filters={
                            "documentHash": document_hash
                        },
                    )
                )

                if entries:
                    event = entries[-1]

                    return {
                        "transaction_hash": w3.to_hex(
                            event["transactionHash"]
                        ),
                        "block_number": event["blockNumber"],
                    }

    except Exception:
        # Event lookup failure does not invalidate
        # a fingerprint confirmed by the contract.
        pass

    return {
        "transaction_hash": None,
        "block_number": None,
    }


# REGISTRATION METADATA

def _metadata(w3, contract, document_hash):
    return {
        "registered_at":
            contract.functions.registeredAt(
                document_hash
            ).call(),

        "registered_by":
            contract.functions.registeredBy(
                document_hash
            ).call(),

        **_find_registration_transaction(
            w3,
            contract,
            document_hash,
        ),
    }


# REGISTRATION ERROR RESPONSE

def _registration_error(
    reason,
    transaction_hash=None,
):
    return {
        "registered": False,
        "already_registered": False,
        "transaction_hash": transaction_hash,
        "reason": reason,
    }


# REGISTER FINGERPRINT ON BLOCKCHAIN

def register_hash_on_chain(file_hash):
    if (
        not settings.evidence_contract_address
        or not settings.blockchain_private_key
    ):
        return _registration_error(
            "Blockchain is not configured."
        )

    try:
        document_hash = _document_hash(file_hash)

    except ValueError:
        return _registration_error(
            "Invalid SHA-256 fingerprint."
        )

    transaction_hash = None

    try:
        w3, contract = _contract()

        # Check existing registration.

        if contract.functions.verifyEvidence(
            document_hash
        ).call():
            return {
                "registered": False,
                "already_registered": True,

                **_metadata(
                    w3,
                    contract,
                    document_hash,
                ),

                "reason": (
                    "This fingerprint is already "
                    "registered on-chain."
                ),
            }

        # Load the signing wallet.

        account = w3.eth.account.from_key(
            settings.blockchain_private_key
        )

        function = contract.functions.registerEvidence(
            document_hash
        )

        pending_nonce = w3.eth.get_transaction_count(
            account.address,
            "pending",
        )

        latest_nonce = w3.eth.get_transaction_count(
            account.address,
            "latest",
        )

        if pending_nonce > latest_nonce:
            return _registration_error(
                "Wallet has a pending transaction. "
                "Check confirmation before retrying."
            )

        # Estimate gas with a 20% safety margin.

        estimated_gas = function.estimate_gas({
            "from": account.address
        })

        gas_limit = (
            estimated_gas * 120 + 99
        ) // 100

        gas_price = w3.eth.gas_price

        # Check wallet balance.

        balance = w3.eth.get_balance(
            account.address
        )

        maximum_cost = gas_limit * gas_price

        if balance < maximum_cost:
            return _registration_error(
                "Insufficient wallet balance "
                "for estimated gas cost."
            )

        # Build the transaction.

        transaction = function.build_transaction({
            "from": account.address,
            "nonce": pending_nonce,
            "chainId": SEPOLIA_CHAIN_ID,
            "gas": gas_limit,
            "gasPrice": gas_price,
        })

        # Sign the transaction.

        signed = account.sign_transaction(
            transaction
        )

        raw = getattr(
            signed,
            "raw_transaction",
            None,
        )

        if raw is None:
            raw = signed.rawTransaction

        transaction_hash = w3.to_hex(
            signed.hash
        )

        # Submit the transaction.

        tx_hash = w3.eth.send_raw_transaction(raw)

        transaction_hash = w3.to_hex(tx_hash)

        # Wait for confirmation.

        receipt = w3.eth.wait_for_transaction_receipt(
            tx_hash,
            timeout=120,
        )

        if receipt.status != 1:
            return _registration_error(
                f"Blockchain transaction failed. "
                f"Gas used: {receipt.gasUsed}; "
                f"gas limit: {gas_limit}. "
                "Check the transaction explorer.",
                transaction_hash,
            )

        # Confirm the fingerprint exists on-chain.

        if not contract.functions.verifyEvidence(
            document_hash
        ).call():
            return _registration_error(
                "Transaction confirmed, but the "
                "fingerprint could not be verified.",
                transaction_hash,
            )

        return {
            "registered": True,
            "already_registered": False,

            "transaction_hash": transaction_hash,

            "block_number": receipt.blockNumber,

            "registered_at":
                contract.functions.registeredAt(
                    document_hash
                ).call(),

            "registered_by":
                contract.functions.registeredBy(
                    document_hash
                ).call(),
        }

    except TimeExhausted:
        return _registration_error(
            "Confirmation timed out. Check the "
            "transaction before retrying.",
            transaction_hash,
        )

    except Exception as exc:
        return _registration_error(
            f"Blockchain registration could not "
            f"be confirmed: {type(exc).__name__}. "
            "Check the transaction status before "
            "retrying if a hash was returned.",
            transaction_hash,
        )


# VERIFY FINGERPRINT ON BLOCKCHAIN

def verify_hash_on_chain(file_hash):
    if not settings.evidence_contract_address:
        return {
            "checked": False,
            "matches": None,
            "reason": (
                "Blockchain verification "
                "is not configured."
            ),
        }

    try:
        document_hash = _document_hash(file_hash)

    except ValueError:
        return {
            "checked": False,
            "matches": None,
            "reason": "Invalid SHA-256 fingerprint.",
        }

    try:
        w3, contract = _contract()

        matches = contract.functions.verifyEvidence(
            document_hash
        ).call()

        if not matches:
            return {
                "checked": True,
                "matches": False,
                "registered_at": None,
                "registered_at_utc": None,
                "registered_by": None,
                "transaction_hash": None,
                "block_number": None,
                "reason": (
                    "Hash not found on configured chain."
                ),
            }

        details = _metadata(
            w3,
            contract,
            document_hash,
        )

        timestamp = details["registered_at"]

        return {
            "checked": True,
            "matches": True,

            **details,

            "registered_at_utc": (
                datetime.fromtimestamp(
                    timestamp,
                    tz=timezone.utc,
                ).isoformat()
                if timestamp
                else None
            ),

            "reason": (
                "Hash found on configured chain."
            ),
        }

    except Exception as exc:
        return {
            "checked": False,
            "matches": None,
            "reason": (
                f"Blockchain unavailable: "
                f"{type(exc).__name__}."
            ),
        }