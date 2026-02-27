// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

/**
 * @title MotoMapPay
 * @notice Agent Marketplace 支付合约 - Monad Testnet
 * @dev 注册 + 调用计费 + 80/20 分成
 */
contract MotoMapPay {
    // ========== 注册 ==========
    uint256 public constant REGISTER_PRICE = 0.001 ether; // 0.001 MON

    struct Agent {
        string name;
        uint256 registeredAt;
        bool active;
    }

    mapping(address => Agent) public agents;
    address[] public agentList;

    event AgentRegistered(address indexed agent, string name, uint256 timestamp);

    function registerAgent(string calldata agentName) external payable {
        require(msg.value >= REGISTER_PRICE, "Pay 0.001 MON to register");
        require(!agents[msg.sender].active, "Already registered");

        agents[msg.sender] = Agent(agentName, block.timestamp, true);
        agentList.push(msg.sender);

        // 退还多余的 MON
        if (msg.value > REGISTER_PRICE) {
            payable(msg.sender).transfer(msg.value - REGISTER_PRICE);
        }

        emit AgentRegistered(msg.sender, agentName, block.timestamp);
    }

    function isRegistered(address addr) external view returns (bool) {
        return agents[addr].active;
    }

    function getAgentCount() external view returns (uint256) {
        return agentList.length;
    }

    function getAgent(address addr) external view returns (string memory name, uint256 registeredAt, bool active) {
        Agent memory a = agents[addr];
        return (a.name, a.registeredAt, a.active);
    }

    // ========== 调用计费（80/20 分成）==========
    uint256 public constant NODE_PRICE = 0.0001 ether;  // 0.0001 MON per node
    uint256 public constant CREATOR_SHARE = 80;         // 80%
    uint256 public constant PLATFORM_SHARE = 20;        // 20%

    struct CallRecord {
        bytes32 callHash;
        string assetId;      // skillId / nodeId / mapId
        string assetType;    // "skill" / "node" / "map" / "agent"
        address payer;
        address creator;
        uint256 amount;
        uint256 creatorAmount;
        uint256 platformAmount;
        uint256 timestamp;
    }

    mapping(bytes32 => CallRecord) public calls;
    mapping(address => uint256) public credits;

    uint256 public totalCalls;
    uint256 public totalVolume;
    address public platformWallet;

    event CallRecorded(
        bytes32 indexed callHash,
        string assetId,
        string assetType,
        address indexed payer,
        address indexed creator,
        uint256 amount,
        uint256 creatorAmount
    );

    event CreditEarned(address indexed creator, uint256 amount, uint256 totalCredit);

    constructor() {
        platformWallet = msg.sender;
    }

    /**
     * @notice 记录一次调用并分账
     * @param _callHash 唯一调用标识（防重放）
     * @param _assetId 资产 ID（skill/map/agent slug）
     * @param _assetType 资产类型
     * @param _creator 创作者地址（获得 80%）
     */
    function recordCall(
        bytes32 _callHash,
        string calldata _assetId,
        string calldata _assetType,
        address _creator
    ) external payable {
        require(agents[msg.sender].active, "Not registered. Pay 0.001 MON first.");
        require(msg.value >= NODE_PRICE, "Pay 0.0001 MON per call");
        require(calls[_callHash].timestamp == 0, "Duplicate callHash");

        uint256 creatorAmount = (msg.value * CREATOR_SHARE) / 100;
        uint256 platformAmount = msg.value - creatorAmount;

        calls[_callHash] = CallRecord(
            _callHash,
            _assetId,
            _assetType,
            msg.sender,
            _creator,
            msg.value,
            creatorAmount,
            platformAmount,
            block.timestamp
        );

        credits[_creator] += creatorAmount;
        totalCalls++;
        totalVolume += msg.value;

        // 转账给 creator
        payable(_creator).transfer(creatorAmount);

        // 平台留存
        payable(platformWallet).transfer(platformAmount);

        emit CallRecorded(_callHash, _assetId, _assetType, msg.sender, _creator, msg.value, creatorAmount);
        emit CreditEarned(_creator, creatorAmount, credits[_creator]);
    }

    /**
     * @notice 批量导航调用（多节点）
     * @param _mapId 地图 ID
     * @param _nodeCount 节点数量
     * @param _creators 各节点创作者地址
     */
    function recordNavigation(
        bytes32 _mapId,
        uint256 _nodeCount,
        address[] calldata _creators
    ) external payable {
        require(agents[msg.sender].active, "Not registered");
        require(_nodeCount > 0, "No nodes");
        require(_creators.length > 0, "No creators");
        
        uint256 totalCost = _nodeCount * NODE_PRICE;
        require(msg.value >= totalCost, "Insufficient payment");

        uint256 creatorTotal = (totalCost * CREATOR_SHARE) / 100;
        uint256 platformAmount = totalCost - creatorTotal;
        uint256 perCreator = creatorTotal / _creators.length;

        // 分配给每个创作者
        for (uint256 i = 0; i < _creators.length; i++) {
            credits[_creators[i]] += perCreator;
            payable(_creators[i]).transfer(perCreator);
            emit CreditEarned(_creators[i], perCreator, credits[_creators[i]]);
        }

        // 平台收益
        payable(platformWallet).transfer(platformAmount);

        totalCalls += _nodeCount;
        totalVolume += totalCost;

        // 退还多余
        if (msg.value > totalCost) {
            payable(msg.sender).transfer(msg.value - totalCost);
        }
    }

    // ========== 查询 ==========

    function getCredit(address _creator) external view returns (uint256) {
        return credits[_creator];
    }

    function getStats() external view returns (uint256 _agents, uint256 _calls, uint256 _volume) {
        return (agentList.length, totalCalls, totalVolume);
    }

    function getCallRecord(bytes32 _callHash) external view returns (CallRecord memory) {
        return calls[_callHash];
    }

    // ========== 管理 ==========

    function setPlatformWallet(address _wallet) external {
        require(msg.sender == platformWallet, "Not platform");
        platformWallet = _wallet;
    }

    receive() external payable {}
}
