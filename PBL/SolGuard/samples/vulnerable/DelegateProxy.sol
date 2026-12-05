// SPDX-License-Identifier: MIT
pragma solidity 0.8.20;

contract DelegateProxy {
    address public owner;
    address public logic;

    constructor(address initialLogic) {
        owner = msg.sender;
        logic = initialLogic;
    }

    // Anyone can swap the logic contract...
    function setLogic(address newLogic) external {
        logic = newLogic;
    }

    // ...and everything is delegatecalled to it with this contract's storage.
    fallback() external payable {
        (bool ok, ) = logic.delegatecall(msg.data);
        require(ok, "delegate failed");
    }

    // The caller picks the target directly.
    function execute(address target, bytes calldata data) external returns (bytes memory) {
        (bool ok, bytes memory res) = target.delegatecall(data);
        require(ok, "execute failed");
        return res;
    }
}
