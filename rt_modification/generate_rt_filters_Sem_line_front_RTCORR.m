%% generate_rt_filters_Sem_line_front_RTCORR.m
% Build the SeminarRoom, 2 m line, front loudspeaker RT filter database.
%
% Input SOFA:
%   ..\generated_databases\mat\zenodo\BRIRs_SeminarRoom_2m_LS-Front.sofa
%
% Output database:
%   ..\generated_databases\mat\RTCORR\filters_rt_Sem_line_front_RTCORR_20260815.mat
%
% Renderer config:
%   ..\config_all\RTCORR\config_mat_rt_Sem_line_front_RTCORR_20260815.txt
%
% Address mapping for binsim_rs.exe:
%   ListenerOrientation(1) = orientation index 1..90, 0, 4, ..., 356 deg
%   ListenerPosition(1)    = line position in cm, 125, 150, ..., 325
%   custom(1)              = RT condition id, 1..numel(factors)
%
% Processing rule for the line database: the high frequency late reverberation
% may be processed per listener position, the low frequency modal part must be
% processed per channel and per position. Accordingly the tail is built once
% per condition and reused across every measurement, while the modal model is
% extracted once per BRIR and reused only across that BRIR's own conditions.

clear; clc;
addpath(fileparts(mfilename('fullpath')));     % this folder, for rtcorr_env
[BINSIM, BORROWED, LRV] = rtcorr_env();

%% settings
fs          = 48000;
mixing_time = 0.05;
schroeder_f = 180;
out_len     = 96000;

% RT conditions. Schneiderwind et al. 2026 names conditions by target T60 in
% seconds on a 0.2 s grid, and the factor is only the means of reaching the
% target. Six entries: the measured original, a synthesized original, and four
% modified. The condition id is the index into the three vectors below and is
% what lands in custom(1).
%
%   id  label     factor   target   achieved at 2.25 m, 0 deg
%    1  measured  1.0000            1.1275 s   bypass, the measurement itself
%    2  RT_0.8    0.6897   0.8 s    0.8015 s
%    3  RT_1.0    0.8838   1.0 s    1.0005 s
%    4  RT_1.1    1.0000   1.1 s    1.1257 s   synthesized unity
%    5  RT_1.4    1.2345   1.4 s    1.4003 s
%    6  RT_1.6    1.4066   1.6 s    1.5992 s
%
% Entries 1 and 4 are both at factor 1.0 and are different signals; synth_unity
% is what separates them. RT_1.6 is the ceiling: its tail runs 1.912 s inside
% the 2 s buffer, so a longer condition would overrun out_len.
%
% The labels are T30 averaged over the 500 Hz and 1 kHz octave bands, both
% ears, at 2.25 m 0 deg. They are not a claim that every band has that T60.
% Achieved values are re-measured per database, since one factor set drives all
% 810 measurements and the table above is one position.
cond_labels = {'measured', 'RT_0.8', 'RT_1.0', 'RT_1.1', 'RT_1.4', 'RT_1.6'};
factors     = [ 1.0000,     0.6897,   0.8838,   1.0000,   1.2345,   1.4066 ];
synth_unity = [ false,      false,    false,    true,     false,    false  ];

% The factors are calibrated against one anchor: SeminarRoom, 2 m line,
% LS-Front, measurement 361 at 2.25 m and 0 deg, measured T30 1.1275 s. They
% transfer along that line, worst case 2.49 pct at 1.25 m, but not to another
% room or another loudspeaker. Any other database needs its own calibration.
rt_calibrated_for = 'Sem_line_front';
this_database     = 'Sem_line_front';

sofa_file = fullfile(BINSIM, 'generated_databases', 'mat', 'zenodo', ...
    'BRIRs_SeminarRoom_2m_LS-Front.sofa');
base_mat = fullfile(LRV, 'mat', 'filters_in_lrv.mat');
out_mat  = fullfile(BINSIM, 'generated_databases', 'mat', 'RTCORR', 'filters_rt_Sem_line_front_RTCORR_20260815.mat');
key_mat = fullfile(BINSIM, 'generated_databases', 'mat', 'RTCORR', 'filters_rt_Sem_line_front_RTCORR_20260815_keys.mat');

% Leave empty for the full database. Set to a small integer only for a pilot
% smoke build; a partial database is not for the demo.
max_positions_for_pilot = [];

% Safety gate. The full 9 position by 90 orientation by 6 condition build takes
% hours and produces a large MAT file, so it has to be asked for deliberately.
confirm_full_generation = false;

if isempty(max_positions_for_pilot) && ~confirm_full_generation
    error(['Full SeminarRoom line-front generation is disabled by default. ', ...
           'For a quick pilot set max_positions_for_pilot = 1. ', ...
           'For the final database set confirm_full_generation = true.']);
end

% Calibration gate. A pilot may run anywhere, since a pilot exists to exercise
% the chain. A full database whose conditions are labelled in seconds may not
% be built with factors calibrated on a different room, because the labels
% would then be wrong rather than merely imprecise.
if isempty(max_positions_for_pilot) && ~strcmp(this_database, rt_calibrated_for)
    error(['RT factors are calibrated for %s but this generator builds %s. ', ...
           'Run the target RT calibration for this database first and set ', ...
           'rt_calibrated_for, or the condition labels in seconds are wrong.'], ...
          rt_calibrated_for, this_database);   %#ok<UNRCH>
    % Never fires here, this is the calibrated database. Kept so a copy made
    % for another room inherits the gate.
end

if ~isempty(max_positions_for_pilot)
    out_mat = fullfile(BINSIM, 'generated_databases', 'mat', sprintf('filters_rt_Sem_line_front_RTCORR_PILOT_pos%d.mat', ...
        max_positions_for_pilot));
    key_mat = fullfile(BINSIM, 'generated_databases', 'mat', sprintf('filters_rt_Sem_line_front_RTCORR_PILOT_pos%d_keys.mat', ...
        max_positions_for_pilot));
    renderer_config = sprintf('..\\config_all\\config_mat_rt_Sem_line_front_RTCORR_PILOT_pos%d.txt', ...
        max_positions_for_pilot);
else
    renderer_config = '..\config_all\RTCORR\config_mat_rt_Sem_line_front_RTCORR_20260815.txt';
end

rtcorr_assert_new(out_mat, key_mat);

%% inspect and load metadata
if ~isfile(sofa_file)
    error('SOFA file missing: %s', sofa_file);
end
if ~isfile(base_mat)
    error('Base filter database missing: %s', base_mat);
end

sofa_fs = h5read(sofa_file, '/Data.SamplingRate');
if round(double(sofa_fs)) ~= fs
    error('SOFA sampling rate %.1f does not match expected %d Hz', sofa_fs, fs);
end

listener_pos = h5read(sofa_file, '/ListenerPosition');  % [3 x M], metres
listener_view = h5read(sofa_file, '/ListenerView');     % [3 x M], degrees
ir_info = h5info(sofa_file, '/Data.IR');
ir_size = ir_info.Dataspace.Size;                       % [N R M]
n_measurements = ir_size(3);

S = load(base_mat);
base_db = S.filter_database;
hp_entries = base_db(strcmp({base_db.type}, 'HP'));
ds_template = base_db(find(strcmp({base_db.type}, 'DS'), 1, 'first'));

positions_m = round(listener_pos', 6);
[unique_positions_m, ~, pos_idx] = unique(positions_m, 'rows', 'stable');
if ~isempty(max_positions_for_pilot)
    keep_pos = 1:min(max_positions_for_pilot, size(unique_positions_m, 1));
else
    keep_pos = 1:size(unique_positions_m, 1);
end

fprintf('SOFA: %s\n', sofa_file);
fprintf('Data.IR: %d samples x %d receiver channels x %d measurements\n', ...
    ir_size(1), ir_size(2), ir_size(3));
fprintf('positions: %d total, using %d\n', size(unique_positions_m, 1), numel(keep_pos));
fprintf('RT conditions: %d\n', numel(factors));
for c = 1:numel(factors)
    if factors(c) == 1 && ~synth_unity(c)
        note = 'measured bypass, the reference condition';
    elseif factors(c) == 1
        note = 'synthesized unity, the reconstruction control';
    else
        note = '';
    end
    fprintf('  %d  %-9s factor %.4f  %s\n', c, cond_labels{c}, factors(c), note);
end
fprintf('output: %s\n', out_mat);

noise = load(fullfile(BORROWED, 'assets', 'BinauralWhiteNoise_KEMAR_Meas_ALFE_Artificial.mat'));
binNoise = noise.binNoise;

%% one shared high frequency late tail per scaling
% Schneiderwind et al. 2026 Sec. 3.1: "For each of the two rooms, one binaural
% late reverb tail was considered per scaling as the late reverberant field was
% assumed not to significantly change along the considered area and be
% perceptually direction-independent after the mixing time. This also
% significantly decreases the time required for processing the data sets."
%
% Measured against each position's own tail at both ends of this line, octave
% band energy agrees within 0.43 dB and T30 within 0.086 s, worst case at
% 250 Hz.
%
% Only the high band is shared. The modal low frequency model stays per BRIR
% and is reset inside the measurement loop below. The low band varies about
% 15 pct along the line against 1 to 4 pct from 500 Hz up, so the two bands are
% not interchangeable here.
%
% One tail per condition, because the decay curves are resampled by the factor,
% so a tail is valid only for its own factor and its own out_len. The measured
% condition is a bypass and never reaches the tail, so it gets none.
%
% Donor: the centre of the line at 0 deg, which for the full build is
% measurement 361 at 2.25 m, the same anchor the factors were calibrated on. A
% pilot falls back to the centre of whatever positions it keeps.
donor_p    = keep_pos(ceil(numel(keep_pos)/2));
donor_cand = find(pos_idx == donor_p);
[~, jz]    = min(abs(double(listener_view(1, donor_cand))));
donor_m    = donor_cand(jz);

b_donor = h5read(sofa_file, '/Data.IR', [1 1 donor_m], [ir_size(1) ir_size(2) 1]);
b_donor = double(squeeze(b_donor));
if size(b_donor, 2) ~= 2
    b_donor = b_donor';
end
fprintf('shared tail donor: measurement %d, %.2f m, %.0f deg\n', donor_m, ...
    unique_positions_m(donor_p, 1), double(listener_view(1, donor_m)));

tail_cache = cell(1, numel(factors));
mp_donor   = [];
for c = 1:numel(factors)
    if factors(c) == 1 && ~synth_unity(c)
        continue;   % the measured condition bypasses and has no synthesized tail
    end
    [~, prt_d] = modify_brir_rt_RTCORR(b_donor, fs, mixing_time, schroeder_f, ...
        factors(c), out_len, binNoise, mp_donor, synth_unity(c));
    if isempty(mp_donor) && isfield(prt_d, 'mp') && ~isempty(prt_d.mp)
        mp_donor = prt_d.mp;   % the donor's own model, reused for its own tails only
    end
    tail_cache{c} = prt_d.high_late_syn;
    fprintf('  tail for condition %d (%s) built\n', c, cond_labels{c});
end

%% build the output database
new_db = base_db([]);
k = 0;

for p_i = keep_pos
    measurement_indices = find(pos_idx == p_i);
    [~, order] = sort(listener_view(1, measurement_indices));
    measurement_indices = measurement_indices(order);

    pos_m = unique_positions_m(p_i, :);
    distance_cm = round(pos_m(1) * 100);
    fprintf('position %d/%d: %.2f m -> ListenerPosition(1)=%d cm, %d orientations\n', ...
        p_i, size(unique_positions_m, 1), pos_m(1), distance_cm, numel(measurement_indices));

    for ii = 1:numel(measurement_indices)
        m = measurement_indices(ii);
        view_az = listener_view(1, m);
        angle_idx = round(double(view_az) / 4) + 1;
        if angle_idx < 1 || angle_idx > 90
            error('Unexpected listener view %.3f deg at measurement %d', view_az, m);
        end

        b = h5read(sofa_file, '/Data.IR', [1 1 m], [ir_size(1) ir_size(2) 1]);
        b = double(squeeze(b));
        if size(b, 2) ~= 2
            b = b';
        end

        mp = [];   % modal model cache, reset for every BRIR: the low frequency
                   % model is position and orientation dependent
        for c = 1:numel(factors)
            ne = ds_template;
            ne.ListenerOrientation = [angle_idx, 0, 0];
            ne.ListenerPosition = [distance_cm, 0, 0];
            ne.SourceOrientation = [0, 0, 0];
            ne.SourcePosition = [0, 0, 0];
            ne.custom = [c, 0, 0];
            % Argument 10 is left empty so n_overlap takes its default of 128.
            % Argument 9 selects the measured bypass or the synthesized unity,
            % argument 11 supplies the shared tail for this condition.
            [ne.filter, prt] = modify_brir_rt_RTCORR(b, fs, mixing_time, ...
                schroeder_f, factors(c), out_len, binNoise, mp, ...
                synth_unity(c), [], tail_cache{c});
            if isempty(mp) && isfield(prt,'mp') && ~isempty(prt.mp)
                mp = prt.mp;   % one modal model per BRIR, shared by its conditions
            end
            k = k + 1;
            new_db(k) = ne;
        end
    end
end

for i = 1:numel(hp_entries)
    k = k + 1;
    new_db(k) = hp_entries(i);
end

filter_database = new_db;
save(out_mat, 'filter_database', '-v7.3');
address_keys = zeros(sum(strcmp({filter_database.type}, 'DS')), 3);
kk = 0;
for i = 1:numel(filter_database)
    if strcmp(filter_database(i).type, 'DS')
        kk = kk + 1;
        address_keys(kk, :) = [
            filter_database(i).ListenerOrientation(1), ...
            filter_database(i).ListenerPosition(1), ...
            filter_database(i).custom(1)
        ];
    end
end
conditions = unique(address_keys(:, 3))';
distances = unique(address_keys(:, 2))';
save(key_mat, 'address_keys', 'conditions', 'distances', '-v7');
fprintf('saved %s (%d entries)\n', out_mat, numel(new_db));
fprintf('saved %s (%d address keys)\n', key_mat, size(address_keys, 1));
fprintf('Renderer config: %s\n', renderer_config);
