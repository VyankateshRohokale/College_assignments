// SPDX-License-Identifier: MIT
pragma solidity 0.8.20;

contract Payout {
    address payable[] public investors;

    function invest() external payable {
        investors.push(payable(msg.sender));
    }

    // One reverting receiver, or a long enough list, blocks everyone forever.
    function distribute() external {
        uint256 share = address(this).balance / investors.length;
        for (uint256 i = 0; i < investors.length; i++) {
            investors[i].transfer(share);
        }
    }
}
