#ifndef _EXPL_DATA_H_
#define _EXPL_DATA_H_

#include <Eigen/Eigen>
#include <iostream>
#include <vector>
#include <trajectory_manager/optimizer.h>

// Undefine uint macro from optimizer.h to avoid conflict with OpenCV
#ifdef uint
#undef uint
#endif

namespace apexnav_planner {

enum FINAL_RESULT { EXPLORE, SEARCH_OBJECT, STUCKING, NO_FRONTIER, REACH_OBJECT };

struct FSMData {
  FSMData()
  {
    trigger_ = false;
    have_odom_ = false;
    have_confidence_ = false;
    have_finished_ = false;
    static_state_ = true;
    state_str_ = { "INIT", "WAIT_TRIGGER", "PLAN_ACTION", "WAIT_ACTION_FINISH", "PUB_ACTION",
      "FINISH" };

    odom_pos_ = Eigen::Vector3d::Zero();
    odom_vel_ = Eigen::Vector3d::Zero();
    odom_omega_ = Eigen::Vector3d::Zero();
    odom_orient_ = Eigen::Quaterniond::Identity();
    odom_yaw_ = 0.0;
    start_pt_ = Eigen::Vector3d::Zero();
    start_vel_ = Eigen::Vector3d::Zero();
    start_yaw_ = Eigen::Vector3d::Zero();
    last_start_pos_ = Eigen::Vector3d(-100, -100, -100);
    // ################################
    // Previous PLAN_ACTION yaw for action-aware soft_reach stuck (turn vs translate).
    // ################################
    last_start_yaw_ = -1000.0;
    last_next_pos_ = Eigen::Vector2d(-100, -100);
    newest_action_ = -1;
    init_action_count_ = 0;
    stucking_action_count_ = 0;
    stucking_next_pos_count_ = 0;
    traveled_path_.clear();

    final_result_ = -1;
    replan_flag_ = true;
    dormant_frontier_flag_ = false;
    escape_stucking_flag_ = false;
    escape_stucking_count_ = 0;
    stucking_points_.clear();
    // ################################
    object_hold_miss_count_ = 0;
    no_frontier_look_count_ = 0;
    // ################################
    target_confirmed_ = false;
    reach_confirm_look_count_ = 0;
    // ################################
    // VLN adapt: anchor next_pos while accumulating ReachConfirmLook budget.
    // ################################
    reach_confirm_anchor_pos_ = Eigen::Vector2d(-1000.0, -1000.0);
    // ################################

    local_pos_ = Eigen::Vector2d(0, 0);
  }
  // FSM data
  bool trigger_, have_odom_, have_confidence_;
  bool have_finished_;
  std::vector<string> state_str_;
  std::vector<Eigen::Vector2d> traveled_path_;

  // odometry state
  Eigen::Vector3d odom_pos_, odom_vel_, odom_omega_;
  Eigen::Quaterniond odom_orient_;
  double odom_yaw_;
  bool static_state_;  // Track if robot is static or moving

  Eigen::Vector3d start_pt_, start_vel_, start_yaw_;
  Eigen::Vector3d last_start_pos_;
  // ################################
  double last_start_yaw_;
  // ################################
  Eigen::Vector2d last_next_pos_;
  int newest_action_;
  int init_action_count_;
  int stucking_action_count_;
  int stucking_next_pos_count_;

  int final_result_;
  bool replan_flag_, dormant_frontier_flag_;
  bool escape_stucking_flag_;
  int escape_stucking_count_;
  Eigen::Vector2d escape_stucking_pos_;
  double escape_stucking_yaw_;
  std::vector<Eigen::Vector3d> stucking_points_;
  // ################################
  // Consecutive planNextBestPoint cycles that returned EXPLORATION while
  // final_result_ was SEARCH_OBJECT (transient object-cloud miss).
  // ################################
  int object_hold_miss_count_;
  // ################################
  // Consecutive NO_FRONTIER outcomes before allowing FINISH→STOP.
  // ################################
  int no_frontier_look_count_;
  // ################################
  // VLN adapt: Python visual-confirm latch + REACH confirm look budget.
  // ################################
  bool target_confirmed_;
  int reach_confirm_look_count_;
  // ################################
  // VLN adapt: next_pos snapshot when confirm-look budget started (same approach).
  // ################################
  Eigen::Vector2d reach_confirm_anchor_pos_;
  // ################################

  Eigen::Vector2d local_pos_;
  LocalTrajectory newest_traj_;  // Store latest planned trajectory
};

struct FSMParam {
  FSMParam()
  {
    vis_scale_ = 0.1;
    replan_time_ = 0.2;
    replan_traj_end_threshold_ = 1.0;
    replan_frontier_change_delay_ = 0.5;
    replan_timeout_ = 2.0;
    // ################################
    enable_no_frontier_look_ = false;  // legacy OFF group default
    // ObjectHold max dist to last approach goal (m). 3.0=legacy; 8.0=fix ON.
    object_hold_max_dist_ = 3.0;
    // Soft REACH: false=MOVE_FORWARD+XY stuck only; true=also TURN with yaw stuck
    // (not successful in-place turn / LOOK with XY unchanged).
    soft_reach_on_any_stuck_ = false;
    // ################################
    // VLN adapt: visual-confirm STOP (Python publishes /habitat/target_confirmed).
    // ################################
    enable_visual_confirm_stop_ = true;
    reach_confirm_look_max_ = 6;
    // ################################

    const double step_length = 0.25;
    const double angle_increment = M_PI / 6;
    action_steps_.clear();
    for (int i = 0; i < 12; ++i) {
      double angle = i * angle_increment;
      Eigen::Vector2d step(step_length * cos(angle), step_length * sin(angle));
      action_steps_.push_back(step);
    }
  }
  double vis_scale_;
  std::vector<Eigen::Vector2d> action_steps_;
  // replan timing parameters (loaded from ros params in ExplorationFSM::init)
  double replan_time_;
  double replan_traj_end_threshold_;
  double replan_frontier_change_delay_;
  double replan_timeout_;
  // ################################
  // OFF (false): legacy NO_FRONTIER→FINISH→STOP. ON (true): bounded lookaround.
  // ################################
  bool enable_no_frontier_look_;
  // ################################
  // Max |current−last_next_pos| to keep ObjectHold (m). See exploration_fsm.h.
  // ################################
  double object_hold_max_dist_;
  // ################################
  // Soft REACH when SEARCH + dist<soft_reach + action-stuck:
  // false: MOVE_FORWARD + XY stuck only (legacy).
  // true: also TURN_LEFT/RIGHT when |Δyaw| < ACTION_ANGLE/2 (obstructed turn);
  //       LOOK (TURN_UP/DOWN) never counts as stuck from XY alone.
  // ################################
  bool soft_reach_on_any_stuck_;
  // ################################
  // VLN adapt: require Python visual confirm before accepting REACH as STOP;
  // also FINISH immediately when /habitat/target_confirmed is true.
  // ################################
  bool enable_visual_confirm_stop_;
  int reach_confirm_look_max_;
};

struct ExplorationData {
  ExplorationData()
  {
    frontiers_.clear();
    frontier_averages_.clear();
    dormant_frontiers_.clear();
    dormant_frontier_averages_.clear();
    objects_.clear();
    object_averages_.clear();
    object_labels_.clear();
    next_pos_ = Eigen::Vector2d(0, 0);
    next_best_path_.clear();
    tsp_tour_.clear();
  }
  std::vector<std::vector<Eigen::Vector2d>> frontiers_, dormant_frontiers_;
  std::vector<Eigen::Vector2d> frontier_averages_, dormant_frontier_averages_;
  std::vector<std::vector<Eigen::Vector2d>> objects_;
  std::vector<Eigen::Vector2d> object_averages_;
  std::vector<int> object_labels_;
  Eigen::Vector2d next_pos_;
  Eigen::Vector2d next_local_pos_;  // Local target position along path
  std::vector<Eigen::Vector2d> next_best_path_;
  std::vector<Eigen::Vector2d> tsp_tour_;
};

struct ExplorationParam {
  enum POLICY_MODE { DISTANCE, SEMANTIC, HYBRID, TSP_DIST };
  // params
  int policy_mode_;
  double sigma_threshold_, max_to_mean_threshold_, max_to_mean_percentage_;
  std::string tsp_dir_;
};

}  // namespace apexnav_planner

#endif
