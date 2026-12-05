// SPDX-License-Identifier: MIT
pragma solidity 0.8.20;

contract UncheckedCalls {
    mapping(address => uint256) public owed;

    function deposit() external payable {
        owed[msg.sender] += msg.value;
    }

    // send() returns false on failure but nobody looks.
    function refund(address payable to, uint256 amount) external {
        require(owed[msg.sender] >= amount, "too much");
        owed[msg.sender] -= amount;
        to.send(amount);
    }

    // The success flag is captured and then forgotten.
    function payOut(address to, uint256 amount) external {
        require(owed[msg.sender] >= amount, "too much");
        owed[msg.sender] -= amount;
        (bool ok, ) = to.call{value: amount}("");
    }
}
