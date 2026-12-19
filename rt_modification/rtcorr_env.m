function [BINSIM, BORROWED, LRV] = rtcorr_env()
%RTCORR_ENV  Resolve the project roots and put the build's code on the path.
%
%   [BINSIM, BORROWED, LRV] = rtcorr_env()
%
%   BINSIM    binsim_rs root, where the built database is written
%   BORROWED  production/borrowed, holding the helper functions the synthesis
%             calls and the binaural noise asset under assets/
%   LRV       workspace root, where the base filter database is read from
%
%   Every path is derived from this file's own location, so a generator
%   resolves correctly from any working directory and the workspace can be
%   moved to another machine without editing paths.

here     = fileparts(mfilename('fullpath'));    % .../production
LRV      = fileparts(here);
BINSIM   = fileparts(LRV);
BORROWED = fullfile(here, 'borrowed');

addpath(here, BORROWED);
end
