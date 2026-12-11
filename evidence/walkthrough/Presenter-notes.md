# MongoDB walkthrough

## When should an order keep its items together?

A customer opens the whole order. A packer changes one item. Which MongoDB layout suits each task?

## What actually ran

The December 10 Linux pilot ran 2,100 requests and passed 46 checks. Its timings are separate from the main study.

## How to check the main results

From the repository root, run python analysis/restore_samples.py and then python analysis/verify_report.py --section all. These commands read the original measurements.

## Reading one complete order

At 10,000 orders, embedding averaged 0.317 ms. Referencing averaged 0.718 ms. Embedding lets MongoDB fetch the header and items together.

## Updating one item

The ranking reversed for a packing update. Referencing averaged 2.086 ms. Embedding averaged 2.813 ms. These are isolated operations on one server.

## Did calibration predict the winner?

We froze the choice before testing fresh orders. It picked the fastest layout in two of six cases. Both were read-heavy. Under heavy writes at 10,000 orders, H100 exceeded both read limits.

## What I would tell a shop

Start with how often customers open orders and how often staff change individual items. Test real order sizes and concurrent users before choosing a cutoff.
