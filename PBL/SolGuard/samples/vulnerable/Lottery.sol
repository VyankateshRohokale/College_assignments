// SPDX-License-Identifier: MIT
pragma solidity 0.8.20;

contract Lottery {
    uint256 public pot;

    function enter() external payable {
        require(msg.value == 0.1 ether, "ticket is 0.1 ether");
        pot += msg.value;
        // "Random" winner derived from the timestamp: validators can nudge it.
        uint256 roll = uint256(keccak256(abi.encodePacked(block.timestamp, msg.sender))) % 10;
        if (roll == 0) {
            uint256 prize = pot;
            pot = 0;
            payable(msg.sender).transfer(prize);
        }
    }
}
