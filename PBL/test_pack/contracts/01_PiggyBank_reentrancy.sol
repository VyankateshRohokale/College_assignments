// SPDX-License-Identifier: MIT
pragma solidity 0.8.20;
contract PiggyBank {
    mapping(address => uint256) public saved;
    function save() external payable { saved[msg.sender] += msg.value; }
    function withdrawAll() external {
        uint256 amount = saved[msg.sender];
        (bool ok, ) = msg.sender.call{value: amount}("");
        require(ok, "failed");
        saved[msg.sender] = 0;
    }
}
