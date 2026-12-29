// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {AccessControl} from "@openzeppelin/contracts/access/AccessControl.sol";

/// @title Immutal daily sealing contract
/// @notice Stores one Merkle root per Malaysia date: the root of every record saved that day,
///         from all companies (UC008, REQ_F301, REQ_F302). Interface as in SRS Table 7.
/// @dev Only the seal date and the daily root are written on-chain, never a reading, a record
///      field or personal data (REQ_NF06). A stored root can never be overwritten or removed,
///      and the contract has no upgrade path: a fix means a new contract at a new address.
contract ImmutalSeal is AccessControl {
    /// @notice Held by the server's sealer wallet (REQ_F304, REQ_NF05).
    bytes32 public constant SEALER_ROLE = keccak256("SEALER_ROLE");

    /// @dev Malaysia date as YYYYMMDD => Merkle root. Zero means not sealed.
    mapping(uint32 day => bytes32 root) private _roots;

    /// @notice Logged for every seal, so seals can be listed and checked on Sepolia Etherscan.
    event DaySealed(uint32 indexed day, bytes32 root, address indexed sealer);

    /// @param admin  Team admin wallet: grants and revokes the sealer role (DEFAULT_ADMIN_ROLE).
    /// @param sealer Server wallet that sends the daily seal (SEALER_ROLE).
    constructor(address admin, address sealer) {
        require(admin != address(0), "Admin is zero address");
        require(sealer != address(0), "Sealer is zero address");
        _grantRole(DEFAULT_ADMIN_ROLE, admin);
        _grantRole(SEALER_ROLE, sealer);
    }

    /// @notice Stores the Merkle root of one day (UC008, REQ_F304, TC008.3).
    /// @param day  Malaysia date of the records, as the number YYYYMMDD, for example 20270301.
    /// @param root Merkle root of the day's record fingerprints.
    function sealDay(uint32 day, bytes32 root) external onlyRole(SEALER_ROLE) {
        require(root != bytes32(0), "Root is zero");
        require(_roots[day] == bytes32(0), "Date already sealed");
        _roots[day] = root;
        emit DaySealed(day, root, msg.sender);
    }

    /// @notice The stored root of a day, or zero if the day is not sealed (UC010, REQ_F402).
    function rootOf(uint32 day) external view returns (bytes32) {
        return _roots[day];
    }
}
