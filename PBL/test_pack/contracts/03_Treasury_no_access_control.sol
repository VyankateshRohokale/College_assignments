// SPDX-License-Identifier: MIT
pragma solidity 0.8.20;
contract Treasury {
    address public owner;
    constructor() { owner = msg.sender; }
    function setOwner(address newOwner) external { owner = newOwner; }
    function sweep(address payable to) external { to.transfer(address(this).balance); }
    receive() external payable {}
}
