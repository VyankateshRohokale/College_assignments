// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

contract SafeToken {
    string public constant name = "Safe Token";
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;
    mapping(address => bool) public isMinter;
    address public admin;
    uint256 public totalSupply;

    constructor() {
        admin = msg.sender;
        isMinter[msg.sender] = true;
    }

    function setMinter(address who, bool on) external {
        require(msg.sender == admin, "not admin");
        isMinter[who] = on;
    }

    function mint(address to, uint256 amount) external {
        require(isMinter[msg.sender], "not minter");
        totalSupply += amount;
        balanceOf[to] += amount;
    }

    function transfer(address to, uint256 amount) external returns (bool) {
        require(balanceOf[msg.sender] >= amount, "balance");
        balanceOf[msg.sender] -= amount;
        balanceOf[to] += amount;
        return true;
    }

    function approve(address spender, uint256 amount) external returns (bool) {
        allowance[msg.sender][spender] = amount;
        return true;
    }

    function transferFrom(address from, address to, uint256 amount) external returns (bool) {
        require(allowance[from][msg.sender] >= amount, "allowance");
        require(balanceOf[from] >= amount, "balance");
        allowance[from][msg.sender] -= amount;
        balanceOf[from] -= amount;
        balanceOf[to] += amount;
        return true;
    }
}
