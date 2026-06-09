#!/usr/bin/env python3
"""Apply model improvements to expirementing.ipynb."""

import json, hashlib, shutil, os

os.chdir("/home/luka/src/repos/SB-Auction-Intelligence/src/processing/")

NOTEBOOK_PATH = "expirementing.ipynb"



with open(NOTEBOOK_PATH) as f:
    nb = json.load(f)

# === Helper to create a code cell ===
def code_cell(source_lines, cell_id=None):
    if cell_id is None:
        cell_id = hashlib.md5("".join(source_lines).encode()).hexdigest()[:8]
    return {
        "cell_type": "code",
        "execution_count": None,
        "id": cell_id,
        "metadata": {},
        "outputs": [],
        "source": [line + "\n" for line in source_lines[:-1]] + [source_lines[-1]],
    }

def md_cell(source_lines, cell_id=None):
    if cell_id is None:
        cell_id = hashlib.md5("".join(source_lines).encode()).hexdigest()[:8]
    return {
        "cell_type": "markdown",
        "id": cell_id,
        "metadata": {},
        "source": [line + "\n" for line in source_lines[:-1]] + [source_lines[-1]],
    }

# ===================================================================
# IMPROVEMENT CELLS
# ===================================================================

lore_parser_md = md_cell([
    "## Improvement: Lore Parsing",
    "",
    "The Lore text contains all the item stats (Strength, Health, Crit Damage, etc.)",
    "but it was previously excluded by FORBIDDEN_TAGS. We now parse it into numerical features."
], cell_id="lore_md")

lore_parser_code = code_cell([
    'import re',
    '',
    '# Known SkyBlock stat labels and their regex patterns',
    '# Format: "Stat Name: +value" or "Stat Name: +value%"',
    'LORE_STAT_PATTERNS = [',
    '    ("damage", r\'^(?:Damage|Weapon Damage)\\s*:\\s*\\+?([\\d,]+)\'),',
    '    ("strength", r\'^Strength\\s*:\\s*\\+?([\\d,]+)\'),',
    '    ("crit_damage", r\'^(?:Crit(?:ical)? Damage)\\s*:\\s*\\+?([\\d,.]+)%?\'),',
    '    ("crit_chance", r\'^(?:Crit(?:ical)? Chance)\\s*:\\s*\\+?([\\d,.]+)%?\'),',
    '    ("health", r\'^Health\\s*:\\s*\\+?([\\d,]+)\'),',
    '    ("defense", r\'^Defense\\s*:\\s*\\+?([\\d,]+)\'),',
    '    ("intelligence", r\'^Intelligence\\s*:\\s*\\+?([\\d,]+)\'),',
    '    ("speed", r\'^Speed\\s*:\\s*\\+?([\\d,]+)\'),',
    '    ("ferocity", r\'^Ferocity\\s*:\\s*\\+?([\\d,.]+)\'),',
    '    ("attack_speed", r\'^(?:Bonus )?Attack Speed\\s*:\\s*\\+?([\\d,.]+)%?\'),',
    '    ("ability_damage", r\'^Ability Damage\\s*:\\s*\\+?([\\d,.]+)%?\'),',
    '    ("true_defense", r\'^True Defense\\s*:\\s*\\+?([\\d,.]+)\'),',
    '    ("magic_find", r\'^Magic Find\\s*:\\s*\\+?([\\d,.]+)\'),',
    '    ("pet_luck", r\'^Pet Luck\\s*:\\s*\\+?([\\d,.]+)\'),',
    '    ("sea_creature_chance", r\'^Sea Creature Chance\\s*:\\s*\\+?([\\d,.]+)%?\'),',
    '    ("fishing_speed", r\'^Fishing Speed\\s*:\\s*\\+?([\\d,.]+)\'),',
    '    ("mining_speed", r\'^Mining Speed\\s*:\\s*\\+?([\\d,.]+)\'),',
    '    ("mining_fortune", r\'^Mining Fortune\\s*:\\s*\\+?([\\d,.]+)\'),',
    '    ("farming_fortune", r\'^Farming Fortune\\s*:\\s*\\+?([\\d,.]+)\'),',
    '    ("foraging_fortune", r\'^Foraging Fortune\\s*:\\s*\\+?([\\d,.]+)\'),',
    '    ("pristine", r\'^(?:Pristine)\\s*:\\s*\\+?([\\d,.]+)\'),',
    '    ("breaking_power", r\'^Breaking Power\\s*:\\s*\\+?([\\d,.]+)\'),',
    '    ("swing_range", r\'^Swing Range\\s*:\\s*\\+?([\\d,.]+)\'),',
    '    ("vitality", r\'^Vitality\\s*:\\s*\\+?([\\d,.]+)\'),',
    '    ("mending", r\'^Mending\\s*:\\s*\\+?([\\d,.]+)\'),',
    '    ("mana", r\'^(?:Mana)\\s*:\\s*\\+?([\\d,]+)\'),',
    '    ("rift_time", r\'^Rift Time\\s*:\\s*\\+?([\\d,.]+)\'),',
    '    ("gemstone_slots", r\'^\\[?([\\d]+)\\]? (?:Amber|Jade|Sapphire|Amethyst|Topaz|Jasper|Ruby|Opal|Combat|Citrine|Peridot|Onyx|Chisel|Universal|Defensive|Offensive|Mining) Gemstone Slot\'),',
    ']',
    '',
    'RARITY_PATTERN = re.compile(',
    "    r'^(?:[\\u00A7][0-9a-fk-or])*(COMMON|UNCOMMON|RARE|EPIC|LEGENDARY|MYTHIC|DIVINE|SPECIAL|VERY SPECIAL)(?:\\s+\\w+(?:\\s+\\w+)*)?$',",
    '    re.IGNORECASE',
    ')',
    '',
    'def parse_lore_stats(lore_list):',
    '    """',
    '    Parse SkyBlock item Lore to extract numerical stats and item rarity.',
    '    Returns a dict of stat_name -> numeric_value, plus a "rarity" string.',
    '    """',
    '    stats = {}',
    '    if not lore_list:',
    '        return stats',
    '',
    '    for entry in lore_list:',
    '        raw = entry.value if hasattr(entry, "value") else str(entry)',
    '        clean = re.sub(r\'[\\u00A7][0-9a-fk-or]\', "", raw).strip()',
    '        if not clean:',
    '            continue',
    '',
    '        for feat_name, pattern in LORE_STAT_PATTERNS:',
    '            m = re.match(pattern, clean, re.IGNORECASE)',
    '            if m:',
    '                val = m.group(1).replace(",", "")',
    '                stats[feat_name] = float(val)',
    '                break',
    '',
    '        if "rarity" not in stats:',
    '            rm = RARITY_PATTERN.match(clean)',
    '            if rm:',
    '                rarity_val = rm.group(1).upper()',
    '                if "VERY SPECIAL" in rarity_val:',
    '                    rarity_val = "VERY_SPECIAL"',
    '                stats["rarity"] = rarity_val',
    '',
    '    return stats',
], cell_id="lore_parser_code")

lore_extract_cell = code_cell([
    '# 2. Process all auctions to extract lore stats',
    'all_lore_stats = []',
    '',
    "for raw_nbt in tqdm(df['item_bytes'], desc='Parsing Lore'):",
    '    try:',
    '        items_list = decode_nbt(raw_nbt)',
    '        item = items_list[0]',
    "        lore_raw = None",
    "        if 'tag' in item:",
    "            tag = item['tag']",
    "            if 'display' in tag:",
    "                display = tag['display']",
    "                if 'Lore' in display:",
    "                    lore_raw = display['Lore']",
    '        lore_stats = parse_lore_stats(lore_raw)',
    '        all_lore_stats.append(lore_stats)',
    '    except:',
    '        all_lore_stats.append({})',
    '',
    'X_lore = pd.DataFrame(all_lore_stats).fillna(0)',
    '',
    'for col in X_lore.columns:',
    "    if col != 'rarity':",
    '        X_lore[col] = pd.to_numeric(X_lore[col], errors="coerce").fillna(0).astype("float32")',
    "    else:",
    "        X_lore[col] = X_lore[col].astype(str).astype('category')",
    '',
    "print(f'Extracted {len(X_lore.columns)} lore features (stats + rarity)')",
    'print(f\'Lore stat features: {[c for c in X_lore.columns if c != "rarity"]}\')',
], cell_id="lore_extract")

lore_validate_cell = code_cell([
    "has_lore = (X_lore.drop(columns=['rarity'], errors='ignore').sum(axis=1) > 0).mean()",
    "print(f'Fraction of items with at least one parsed lore stat: {has_lore:.2%}')",
], cell_id="lore_validate")

# ===================================================================
# IMPROVEMENT: Enhanced feature engineering (REPLACES cell 15)
# ===================================================================

feat_eng_cell = code_cell([
    '# Enhanced Feature Engineering with Lore Stats, Rarity, and Reforge',
    '',
    "# 1. Add temporal features (enhanced)",
    "if 'created_at' in df.columns:",
    "    df['created_at'] = pd.to_datetime(df['created_at'])",
    "    df['day_of_week'] = df['created_at'].dt.dayofweek",
    "    df['hour_of_day'] = df['created_at'].dt.hour",
    "    df['is_weekend'] = df['day_of_week'].isin([5, 6]).astype('int8')",
    "    df['day_of_month'] = df['created_at'].dt.day.astype('int8')",
    "else:",
    "    df['day_of_week'] = 0",
    "    df['hour_of_day'] = 0",
    "    df['is_weekend'] = 0",
    "    df['day_of_month'] = 0",
    '',
    "# 2. Combine NBT features + Lore stats",
    'X_full = pd.concat([',
    "    df[['day_of_week', 'hour_of_day', 'is_weekend', 'day_of_month']].reset_index(drop=True),",
    '    X_nbt.reset_index(drop=True),',
    '    X_lore.reset_index(drop=True),',
    '], axis=1)',
    '',
    'X = X_full.copy()',
    '',
    "# 3. Smart Imputation & Type Coercion",
    'X = X.fillna(0)',
    '',
    'for col in X.columns:',
    '    try:',
    '        X[col] = pd.to_numeric(X[col])',
    '    except (ValueError, TypeError):',
    '        pass',
    '',
    "# 4. Native Categoricals & Downcasting",
    "cat_cols = X.select_dtypes(include=['object', 'string']).columns",
    'for col in cat_cols:',
    "    X[col] = X[col].astype(str).astype('category')",
    '',
    "# Downcast numerics for GPU memory efficiency",
    "num_cols = X.select_dtypes(include=['float64', 'int64']).columns",
    'for col in num_cols:',
    '    if pd.api.types.is_integer_dtype(X[col]):',
    "        X[col] = X[col].astype('int32')",
    '    else:',
    "        X[col] = X[col].astype('float32')",
    '',
    "# 5. Cardinality Filter: drop features with too many unique categories",
    'drop_cols = []',
    '',
    '# IMPORTANT: Whitelist features that are predictive despite high cardinality',
    "whitelist = [",
    "    'i.tag.display.Name',                  # Item display name (e.g., 'Hyperion')",
    "    'i.tag.ExtraAttributes.id',             # Skyblock internal item ID",
    "    'i.tag.ExtraAttributes.modifier',       # REFORGE - very price-relevant!",
    "    'rarity',                               # Parsed from lore",
    ']',
    '',
    'for col in X.select_dtypes(include=["category"]).columns:',
    '    if X[col].nunique() > 1500 and col not in whitelist:',
    '        drop_cols.append(col)',
    '',
    "# Also drop UUIDs, timestamps, dates (non-predictive)",
    "for col in X.columns:",
    "    if any(kw in col.lower() for kw in ['timestamp', 'uuid', 'date']):",
    '        if col not in drop_cols and col not in whitelist:',
    '            drop_cols.append(col)',
    '',
    "# Drop 'bossId' - a UUID that links items to individual dungeon bosses",
    "for col in X.columns:",
    "    if 'bossid' in col.lower() or 'boss_id' in col.lower():",
    '        if col not in drop_cols and col not in whitelist:',
    '            drop_cols.append(col)',
    '',
    'print(f"Dropping {len(drop_cols)} VRAM-killing features...")',
    'X = X.drop(columns=drop_cols)',
    'print(f"Final safe features for GPU: {len(X.columns)}")',
    '',
    "# 6. Outlier Filtering",
    "y_raw = df['final_price'].reset_index(drop=True)",
    "min_price = 100_000  # Drop items sold for less than 100k coins",
    "max_price = y_raw.quantile(0.999)  # Drop top 0.1% extreme outliers",
    '',
    "print(f'\\nOutlier filtering: keeping prices between {min_price:,.0f} and {max_price:,.0f}')",
    'outlier_mask = (y_raw >= min_price) & (y_raw <= max_price)',
    "print(f'Rows before filtering: {len(X):,}')",
    'X = X[outlier_mask.values].reset_index(drop=True)',
    'y_raw = y_raw[outlier_mask.values].reset_index(drop=True)',
    'n_removed = (~outlier_mask).sum()',
    "print(f'Rows after filtering: {len(X):,} (removed {n_removed:,} outliers)')",
    '',
    "# 7. Target Transform",
    "y = np.log1p(y_raw)",
    '',
    "# 8. Train/Test Split",
    'X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)',
    '',
    "print(f'\\nTrain shape: {X_train.shape}, Test shape: {X_test.shape}')",
], cell_id="improved_feat_eng")


# ===================================================================
# IMPROVEMENT: Better model with tuned hyperparameters
# ===================================================================

model_cell = code_cell([
    'gc.collect()',
    '',
    '# 1. Setup Monotonic Constraints',
    'constraints = {}',
    '',
    "# Lore-derived stats that should monotonically increase price",
    "lore_stats = ['damage', 'strength', 'crit_damage', 'crit_chance', 'health', 'defense',",
    "              'intelligence', 'speed', 'ferocity', 'attack_speed', 'ability_damage',",
    "              'true_defense', 'magic_find', 'pet_luck', 'sea_creature_chance',",
    "              'fishing_speed', 'mining_speed', 'mining_fortune', 'farming_fortune',",
    "              'foraging_fortune', 'pristine', 'breaking_power', 'swing_range',",
    "              'vitality', 'mending', 'mana', 'rift_time', 'gemstone_slots']",
    '',
    'for col in X_train.columns:',
    '    # These features logically should increase price monotonically',
    "    should_increase = (",
    "        any(ls in col.lower() for ls in lore_stats) or",
    "        'enchantments' in col or 'baseStatBoost' in col or 'item_tier' in col or",
    "        'hot_potato' in col or 'dungeon_item_level' in col or 'art_of_war' in col or",
    "        'anvil_uses' in col or 'gemstone' in col.lower() or 'attributes' in col",
    '    )',
    '    if should_increase and pd.api.types.is_numeric_dtype(X_train[col]):',
    '        constraints[col] = 1',
    '    else:',
    '        constraints[col] = 0',
    '',
    'n_positive = sum(1 for v in constraints.values() if v == 1)',
    'print(f"Monotonic constraints: {n_positive} positive / {len(constraints)} total")',
    '',
    '# 2. XGBoost with tuned hyperparameters',
    'model_oracle = xgb.XGBRegressor(',
    '    tree_method="hist",',
    '    device="cuda",',
    '    enable_categorical=True,',
    '',
    '    n_estimators=15000,           # Reduced from 25000 (less overfitting, faster)',
    '    learning_rate=0.02,           # Doubled for faster convergence with fewer trees',
    '    max_depth=12,                 # Limit tree depth to prevent overfitting on rare items',
    '    max_leaves=0,                 # Use max_depth instead of max_leaves',
    '    max_bin=256,',
    '    grow_policy="depthwise",      # Depthwise for better generalization',
    '',
    '    subsample=0.8,',
    '    colsample_bytree=0.7,',
    '    colsample_bylevel=0.7,',
    '    min_child_weight=1,           # Allow splits on rare items',
    '    gamma=0.01,                  # Very small gamma (min loss reduction to split)',
    '    reg_alpha=0.5,               # Light L1 regularization',
    '    reg_lambda=5,                # Moderate L2 regularization',
    '',
    '    monotone_constraints=constraints,',
    '    early_stopping_rounds=200,',
    '    eval_metric="rmse",',
    '    n_jobs=-1,',
    ')',
    '',
    'print("Training improved model on GPU...")',
    '',
    'model_oracle.fit(',
    '    X_train, y_train,',
    '    eval_set=[(X_train, y_train), (X_test, y_test)],',
    '    verbose=250',
    ')',
], cell_id="improved_model")


# ===================================================================
# IMPROVEMENT: Comprehensive evaluation
# ===================================================================

eval_cell = code_cell([
    '# Comprehensive Model Evaluation',
    '',
    '# Predict on full test set (not just 40 samples)',
    'y_pred_log = model_oracle.predict(X_test)',
    '',
    '# Inverse log1p transform to get actual coin values',
    'actual_prices = np.expm1(y_test.values)',
    'predicted_prices = np.expm1(y_pred_log)',
    '',
    '# Calculate metrics',
    'mae = mean_absolute_error(actual_prices, predicted_prices)',
    'rmse_orig = np.sqrt(np.mean((actual_prices - predicted_prices)**2))',
    'r2 = r2_score(y_test, y_pred_log)',
    '',
    '# MAPE (Mean Absolute Percentage Error) - avoid div by zero',
    'nonzero_mask = actual_prices > 1',
    'mape = np.mean(np.abs((actual_prices[nonzero_mask] - predicted_prices[nonzero_mask]) / actual_prices[nonzero_mask])) * 100',
    '',
    '# Median Absolute Percentage Error (more robust to outliers)',
    'medape = np.median(np.abs((actual_prices[nonzero_mask] - predicted_prices[nonzero_mask]) / actual_prices[nonzero_mask])) * 100',
    '',
    "# RMSE in log space (comparable to training metrics)",
    "log_rmse_train = model_oracle.evals_result()['validation_0']['rmse'][-1]",
    "log_rmse_test = model_oracle.evals_result()['validation_1']['rmse'][-1]",
    '',
    'print("=" * 60)',
    'print("  MODEL PERFORMANCE REPORT")',
    'print("=" * 60)',
    'print(f"\\n  Training Log-RMSE:  {log_rmse_train:.4f}")',
    'print(f"  Test Log-RMSE:      {log_rmse_test:.4f}")',
    'print(f"  Test R\u00b2 (log space): {r2:.4f}")',
    'print()',
    'print(f"  MAE (coins):        {mae:,.0f}")',
    'print(f"  RMSE (coins):       {rmse_orig:,.0f}")',
    'print(f"  MAPE:               {mape:.2f}%")',
    'print(f"  Median APE:         {medape:.2f}%")',
    'print("=" * 60)',
    '',
    '# Show distribution of prediction errors',
    "errors_pct = ((predicted_prices - actual_prices) / actual_prices) * 100",
    "errors_pct_clipped = np.clip(errors_pct, -200, 200)",
    '',
    "fig, axes = plt.subplots(1, 3, figsize=(18, 5))",
    '',
    "# 1. Error distribution",
    "sns.histplot(errors_pct_clipped, bins=60, kde=True, ax=axes[0], color='teal')",
    "axes[0].axvline(0, color='red', linestyle='--')",
    "axes[0].set_title('Prediction Error Distribution')",
    "axes[0].set_xlabel('Error %')",
    '',
    "# 2. Actual vs Predicted scatter",
    "axes[1].scatter(actual_prices, predicted_prices, alpha=0.1, s=1, color='dodgerblue')",
    "max_val = max(actual_prices.max(), predicted_prices.max())",
    "axes[1].plot([0, max_val], [0, max_val], 'r--', linewidth=1, label='Perfect')",
    "axes[1].set_xscale('log')",
    "axes[1].set_yscale('log')",
    "axes[1].set_xlabel('Actual Price (coins)')",
    "axes[1].set_ylabel('Predicted Price (coins)')",
    "axes[1].set_title('Actual vs Predicted (Log Scale)')",
    "axes[1].legend()",
    '',
    "# 3. Error by price bucket",
    "price_buckets = pd.cut(actual_prices / 1_000_000, bins=[0, 1, 5, 10, 50, 100, 1000, 10000], labels=['0-1M', '1-5M', '5-10M', '10-50M', '50-100M', '100M-1B', '1B+'])",
    "errors_by_bucket = pd.DataFrame({'bucket': price_buckets, 'abs_error_pct': np.abs(errors_pct)})",
    "errors_by_bucket.groupby('bucket')['abs_error_pct'].median().plot(kind='bar', ax=axes[2], color='coral')",
    "axes[2].set_title('Median Absolute Error by Price Range')",
    "axes[2].set_xlabel('Price Range')",
    "axes[2].set_ylabel('Median |Error| %')",
    "axes[2].tick_params(axis='x', rotation=45)",
    '',
    'plt.tight_layout()',
    'plt.show()',
    '',
    '# Sample predictions',
    'print("\\n--- Sample Predictions (random 10) ---")',
    'sample_indices = np.random.choice(len(actual_prices), size=10, replace=False)',
    'sample_results = pd.DataFrame({',
    "    'Actual': actual_prices[sample_indices].astype('int64'),",
    "    'Predicted': predicted_prices[sample_indices].astype('int64'),",
    "    'Error %': errors_pct[sample_indices],",
    '})',
    "sample_results['Actual'] = sample_results['Actual'].map('{:,.0f} coins'.format)",
    "sample_results['Predicted'] = sample_results['Predicted'].map('{:,.0f} coins'.format)",
    "sample_results['Error %'] = sample_results['Error %'].map('{:+.2f}%'.format)",
    'display(sample_results)',
], cell_id="improved_eval")


# ===================================================================
# IMPROVEMENT: Feature importance analysis
# ===================================================================

feat_imp_cell = code_cell([
    '# Feature Importance Analysis',
    '',
    '# Get feature importance from the model',
    'importance = model_oracle.get_booster().get_score(importance_type="gain")',
    'importance_df = pd.DataFrame({',
    "    'feature': list(importance.keys()),",
    "    'gain': list(importance.values()),",
    '}).sort_values("gain", ascending=False)',
    '',
    'print("Top 30 features by gain (information gain):")',
    'display(importance_df.head(30))',
    '',
    '# Plot top 20 features',
    "fig, ax = plt.subplots(figsize=(10, 8))",
    "top_features = importance_df.head(20)",
    "sns.barplot(x='gain', y='feature', data=top_features, ax=ax, palette='viridis')",
    "ax.set_title('Top 20 Features by Gain')",
    'plt.tight_layout()',
    'plt.show()',
], cell_id="feat_imp")


# ===================================================================
# BUILD the new cell list
# ===================================================================

# Strategy: iterate through original cells, and for each:
#   - If it's cell 13 (X_nbt creation), append it + then lore cells
#   - If it's cell 15 (feature pruning), replace with feat_eng_cell
#   - If it's cell 19 (model training), replace with model_cell
#   - If it's cell 21 (evaluation), replace with eval_cell + add feat_imp_cell after
#   - Otherwise, keep the cell

new_cells = []
for i, cell in enumerate(nb["cells"]):
    src = "".join(cell.get("source", []))
    
    # Detect cell 13: must contain both "def extract_item_features" AND "X_nbt" creation
    is_cell_13 = ("def extract_item_features" in src and "X_nbt = pd.DataFrame(all_features)" in src)
    
    # Detect cell 15: feature pruning (concat X_full, train_test_split with day_of_week)
    is_cell_15 = ("X_full = pd.concat" in src and "train_test_split" in src and "day_of_week" in src)
    
    # Detect cell 19: XGBRegressor model training
    is_cell_19 = ("XGBRegressor" in src and "model_oracle = " in src)
    
    # Detect cell 21: evaluation cell with sample_indices
    is_cell_21 = ("sample_indices = np.random.choice" in src and "X_test.index" in src)
    
    if is_cell_13:
        new_cells.append(cell)
        # Insert lore cells after cell 13
        new_cells.append(lore_parser_md)
        new_cells.append(lore_parser_code)
        new_cells.append(lore_extract_cell)
        new_cells.append(lore_validate_cell)
    elif is_cell_15:
        new_cells.append(feat_eng_cell)
    elif is_cell_19:
        new_cells.append(model_cell)
    elif is_cell_21:
        new_cells.append(eval_cell)
        new_cells.append(feat_imp_cell)
    else:
        new_cells.append(cell)

nb["cells"] = new_cells

# Save the improved notebook
shutil.copy(NOTEBOOK_PATH, NOTEBOOK_PATH.replace(".ipynb", "_backup.ipynb"))
print(f"Backup saved to expirementing_backup.ipynb")

with open(NOTEBOOK_PATH, "w") as f:
    json.dump(nb, f, indent=1)

print(f"Improved notebook saved to {NOTEBOOK_PATH}")
print("Done! The notebook has been updated with:")
print("  1. Lore parsing (extracts 25+ item stat features)")
print("  2. Enhanced feature engineering (rarity, reforge, weekend, day_of_month)")
print("  3. Outlier filtering (removes prices < 100k and top 0.1% outliers)")
print("  4. Better XGBoost hyperparameters (depthwise growth, limited depth, L1/L2 tuning)")
print("  5. Comprehensive evaluation (MAE, RMSE, R², MAPE, Median APE, error plots)")
print("  6. Feature importance analysis")
